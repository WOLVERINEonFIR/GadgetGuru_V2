import os
import json
import logging
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Optional
import psycopg
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.shortlist import shortlist
from app.scoring import score_and_rank
from app.rank import GeminiUnavailableError, rank
from app.retailer_urls import retailer_search_urls

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise SystemExit("DATABASE_URL not set")

app = FastAPI(title="GadgetGuru")
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
def recommendation_rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={"detail": "Recommendation request limit exceeded. Please try again later."},
    )


FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://localhost:3000"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

VALID_INTENTS = {
    "performance_gaming", "camera_creation", "battery_endurance",
    "everyday_value", "media_productivity", "design_durability",
}
LOGGER = logging.getLogger(__name__)
RECOMMEND_RATE_LIMIT = os.getenv("RECOMMEND_RATE_LIMIT", "10/minute")

class RecommendRequest(BaseModel):
    intent: str
    price_min: float = Field(0, ge=0)
    price_max: float = Field(..., gt=0)
    user_text: Optional[str] = ""
    allow_stretch: bool = True
    brands: list[str] = Field(default_factory=list)


class CompareDevicesRequest(BaseModel):
    device_ids: list[str | int] = Field(default_factory=list)
    intent: str = "balanced"


ROW_TOKENS = ("rest of world", "row", "global", "international")


def _india_region_priority(regions_or_market) -> int:
    """
    2 = Explicitly mentions India
    1 = Rest of World / ROW / Global / International
    0 = Unspecified / empty
   -1 = Exclusive to non-India regions (e.g., US/CA/CN only)
    """
    if not regions_or_market:
        return 0
    if isinstance(regions_or_market, str):
        items = [regions_or_market.lower()]
    else:
        items = [str(r).lower() for r in regions_or_market if r]

    if not items:
        return 0
    if any("india" in r for r in items):
        return 2
    if any(tok in r for r in items for tok in ROW_TOKENS):
        return 1
    return -1


def _normalize_india_specs(specs: dict) -> dict:
    """Promote India (or ROW/Global fallback) variants to index 0 across all hardware blocks."""
    if not specs:
        return specs
    specs = dict(specs)

    # 1. Match cheapest India price_offer -> RAM/storage variant
    india_offers = [
        o for o in (specs.get("price_offers") or [])
        if (o.get("market") or "").lower() == "india" and o.get("amount")
    ]
    if india_offers:
        cheapest = min(india_offers, key=lambda o: o["amount"])
        target_vid = cheapest.get("variant_id")
        variants = list(specs.get("variants") or [])
        matched = next((v for v in variants if v.get("variant_id") == target_vid), None)
        if matched:
            specs["variants"] = [matched] + [v for v in variants if v.get("variant_id") != target_vid]
            mem = dict(specs.get("memory") or {})
            if matched.get("ram_gb"):
                mem["ram_gb_options"] = sorted(
                    {r for r in (mem.get("ram_gb_options") or []) if r >= matched["ram_gb"]} | {matched["ram_gb"]}
                )
            if matched.get("storage_gb"):
                mem["storage_gb_options"] = sorted(
                    {s for s in (mem.get("storage_gb_options") or []) if s >= matched["storage_gb"]} | {matched["storage_gb"]}
                )
            specs["memory"] = mem

    # 2. Sort chipset, cpu, and gpu variants by India -> ROW/Global -> others
    perf = dict(specs.get("performance") or {})
    for key in ("chipset", "cpu", "gpu"):
        block = dict(perf.get(key) or {})
        v_list = list(block.get("variants") or [])
        if len(v_list) > 1:
            v_list.sort(key=lambda v: -_india_region_priority(v.get("regions")))
            block["variants"] = v_list
            if v_list[0].get("model"):
                block["model"] = v_list[0]["model"]
            perf[key] = block
    specs["performance"] = perf

    # 3. Pick best matching battery entry (India > ROW/Global > default)
    bat = dict(specs.get("battery") or {})
    by_market = list(bat.get("capacity_by_market") or [])
    if by_market:
        best_bat = max(by_market, key=lambda b: _india_region_priority(b.get("market")))
        if _india_region_priority(best_bat.get("market")) >= 1:
            if best_bat.get("capacity_mah"):
                bat["capacity_mah"] = best_bat["capacity_mah"]
            if best_bat.get("type"):
                bat["type"] = best_bat["type"]
    specs["battery"] = bat

    return specs



def _phone_product_response(row: dict) -> dict:
    specs = row.get("specs") or {}
    if isinstance(specs, str):
        specs = json.loads(specs)
    specs = _normalize_india_specs(specs)
    product = dict(specs)
    identity = dict(product.get("identity") or {})
    identity.setdefault("brand", row.get("brand"))
    identity.setdefault("model_name", row.get("model_name"))
    product.update({
        "_id": str(row["id"]),
        "id": row["id"],
        "brand": row.get("brand"),
        "model_name": row.get("model_name"),
        "name": row.get("model_name"),
        "identity": identity,
        "retailer_urls": retailer_search_urls(row.get("brand"), row.get("model_name")),
    })
    return product


def _recommendation_pick(phone: dict, rank_value: int, ai_score=None, reason=None) -> dict:
    return {
        "rank": rank_value,
        "id": phone["id"],
        "brand": phone["brand"],
        "model_name": phone["model_name"],
        "price_min_inr": float(phone["price_min_inr"]),
        "score": phone.get("score"),
        "ai_score": ai_score,
        "reason": reason,
        "specs": _normalize_india_specs(phone["specs"]),
        "scores": phone.get("scores"),
        "is_stretch": phone.get("is_stretch", False),
        "retailer_urls": retailer_search_urls(phone["brand"], phone["model_name"]),
    }


def _deterministic_picks(phones: list[dict]) -> list[dict]:
    ordered = sorted(phones, key=lambda phone: (-float(phone.get("score") or 0), phone["id"]))
    return [_recommendation_pick(phone, index, ai_score=None, reason=None) for index, phone in enumerate(ordered, 1)]

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/ready")
def readiness():
    try:
        with psycopg.connect(
            DATABASE_URL,
            sslmode="require",
            connect_timeout=5,
            options="-c statement_timeout=5000"
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()

        return {"ok": True, "database": "connected"}

    except Exception:
        LOGGER.exception("Database readiness check failed")
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

@app.get("/brands")
def get_brands():
    with psycopg.connect(DATABASE_URL, sslmode="require", connect_timeout=10, options="-c statement_timeout=15000") as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT brand, COUNT(*) AS phone_count
                FROM phones
                WHERE brand IS NOT NULL
                  AND btrim(brand) <> ''
                GROUP BY brand
                ORDER BY brand
            """)
            brands = {
                row[0]: row[1]
                for row in cur.fetchall()
            }

    return {"brands": brands}


@app.get("/phones")
def get_phones(
    brand: Optional[str] = None,
    min_price: float = 0,
    max_price: Optional[float] = None,
    limit: int = 2000,
):
    with psycopg.connect(DATABASE_URL, sslmode="require", connect_timeout=10, options="-c statement_timeout=15000") as conn:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            cur.execute("""
                SELECT id, brand, model_name, price_min_inr, specs
                FROM phones
                WHERE has_price_data = true
                  AND (%s::text IS NULL OR LOWER(brand) = LOWER(%s))
                  AND price_min_inr >= %s
                  AND (%s::numeric IS NULL OR price_min_inr <= %s)
                ORDER BY price_min_inr ASC
                LIMIT %s
            """, (brand, brand, min_price, max_price, max_price, limit))
            phones = [_phone_product_response(row) for row in cur.fetchall()]

    return {"phones": phones}


@app.post("/compare-devices")
def compare_devices(req: CompareDevicesRequest):
    devices = []
    with psycopg.connect(DATABASE_URL, sslmode="require", connect_timeout=10, options="-c statement_timeout=15000") as conn:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
            for device_id in req.device_ids:
                identifier = str(device_id)
                cur.execute("""
                    SELECT id, brand, model_name, price_min_inr, specs
                    FROM phones
                    WHERE id::text = %s OR model_name = %s OR slug = %s
                    LIMIT 1
                """, (identifier, identifier, identifier))
                row = cur.fetchone()
                if row:
                    devices.append(_phone_product_response(row))

    return {"intent": req.intent, "count": len(devices), "devices": devices}

@app.post("/recommend")
@limiter.limit(RECOMMEND_RATE_LIMIT)
def recommend(request: Request, req: RecommendRequest):
    if req.intent not in VALID_INTENTS:
        raise HTTPException(400, f"intent must be one of {sorted(VALID_INTENTS)}")
    if req.price_min > req.price_max:
        raise HTTPException(400, "price_min > price_max")

    with psycopg.connect(DATABASE_URL, sslmode="require", connect_timeout=10, options="-c statement_timeout=15000") as conn:
        candidates = shortlist(
            conn, req.intent, req.price_min, req.price_max,
            limit=200, allow_stretch=req.allow_stretch,
            brands=req.brands,
        )
        if not candidates:
            raise HTTPException(404, "No phones matched the price range")

        for c in candidates:
            c["specs"] = _normalize_india_specs(c.get("specs") or {})

        # Separate in-budget from stretch so we can cap stretch at 2
        in_budget = [c for c in candidates if not c.get("is_stretch")]
        stretch_pool = [c for c in candidates if c.get("is_stretch")]

        # Score in-budget: take top 12
        top_in_budget = score_and_rank(in_budget, req.intent, top_n=12, price_max=req.price_max)

        # Score stretch: take top 3, but only if they're genuinely competitive
        # (must score within 15 points of the #1 in-budget phone)
        stretch_picks = []
        if stretch_pool and top_in_budget:
            stretch_scored = score_and_rank(stretch_pool, req.intent, top_n=3, price_max=req.price_max)
            best_score = top_in_budget[0]["score"]
            stretch_picks = [s for s in stretch_scored if s["score"] >= best_score - 15]

        top10 = top_in_budget + stretch_picks[:3]

        try:
            ranking = rank(top10, req.intent, req.user_text or "")
        except GeminiUnavailableError as error:
            LOGGER.warning("Serving deterministic recommendations because Gemini status is %s", error.ai_status)
            return {
                "intent": req.intent,
                "summary": "",
                "ai_status": error.ai_status,
                "picks": _deterministic_picks(top10),
            }


        by_id = {r["id"]: r for r in top10}
        picks = []

        for p in ranking.get("picks", []):
            phone = by_id.get(p["id"])
            if not phone:
                continue

            picks.append(_recommendation_pick(
                phone,
                p["rank"],
                ai_score=p["ai_score"],
                reason=p.get("reason") if p["rank"] <= 6 else None,
            ))

        picks.sort(key=lambda p: p["rank"])

        return {
            "intent": req.intent,
            "summary": ranking.get("summary", ""),
            "ai_status": "available",
            "picks": picks,
        }
