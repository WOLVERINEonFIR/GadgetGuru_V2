import json
import logging
import os
import threading
import time

from dotenv import load_dotenv
from google import genai

from .llm_card import render_llm_card

load_dotenv()

LOGGER = logging.getLogger(__name__)
QUOTA_COOLDOWN_SECONDS = int(os.getenv("GEMINI_QUOTA_COOLDOWN_SECONDS", "3600"))
TRANSIENT_COOLDOWN_SECONDS = int(os.getenv("GEMINI_TRANSIENT_COOLDOWN_SECONDS", "300"))
CONFIGURATION_COOLDOWN_SECONDS = int(os.getenv("GEMINI_CONFIGURATION_COOLDOWN_SECONDS", "3600"))

_api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=_api_key) if _api_key else None
MODEL = "gemini-3.5-flash-lite"

INTENT_DEFINITIONS = {
    "performance_gaming": "the user wants maximum gaming and processing performance — prioritize AnTuTu/GeekBench scores, chipset tier, and high refresh rate.",
    "camera_creation": "the user prioritizes camera quality — weight main sensor resolution, OIS, telephoto presence, and aperture (lower f-number is better).",
    "battery_endurance": "the user wants maximum battery life — prioritize mAh capacity, active-use minutes, and fast charging wattage.",
    "everyday_value": "the user wants a well-rounded phone with no major weaknesses at a fair price. Do NOT simply pick the cheapest option — prioritize phones that are strong across performance, camera, battery, and display.",
    "media_productivity": "the user prioritizes display and media — weight screen size, brightness, refresh rate, and stereo speakers.",
    "design_durability": "the user prioritizes build quality and/or compact size — weight IP rating, weight in grams, and premium materials.",
}

SYSTEM_PROMPT = """You are an expert smartphone advisor for buyers in India.

You receive a user's intent, optional free text, and a shortlist of up to 15 phones.
Evaluate every candidate against the user's requirements.

Return ONLY valid JSON in this exact shape:
{
  "picks": [
    {
      "id": <int>,
      "rank": <int>,
      "ai_score": <int>,
      "reason": "<one sentence for ranks 1-5 only>"
    }
  ],
  "summary": "<one sentence overall>"
}

Rules:
1. Evaluate every candidate provided. Do not omit any candidate.
2. Return every candidate ID exactly once. Never invent an ID.
3. Assign each candidate an `ai_score` (0-100) that strictly reflects your final fit ranking—start from the deterministic score (within +/- 12 points), reward phones matching `User notes`, and penalize phones that miss `User notes` (e.g., bulky phones when compact is requested) or are over-budget stretch picks.
4. Rank all candidates from 1 (best) to N (worst) in strictly descending order of `ai_score`, with no duplicate ranks.
5. Return candidates ordered by `rank`, best first.
6. Generate a concise, specific recommendation `reason` (1 sentence) for ranks 1, 2, 3, 4, and 5 only.
7. For ranks 6 and below, set "reason" to null.
8. Elevate a candidate ranked #5-15 by the deterministic scorer into the Top 5 ONLY if `User notes` request a specific priority (e.g., compact size, iOS, clean UI, wireless charging) or a higher-ranked phone has an obvious spec compromise.
9. Account for [STRETCH] candidates (~5% over budget): allow at most 1 [STRETCH] phone in the Top 5, and NEVER place a [STRETCH] phone at Rank #1 unless no in-budget candidate satisfies the user's explicit User notes.
10. Avoid packing the Top 5 with redundant options: do not include multiple consecutive generations of the exact same model line (e.g., a base/pro model and its direct successor) in the Top 5 unless the user explicitly asks to compare generations or no distinct alternatives exist.
11. Write `summary` as one natural, shopper-friendly sentence without mentioning internal scoring rules or formulas.
12. STRICT GROUNDING: Rely exclusively on the specifications, features, and numbers explicitly provided in each candidate's card above. Never infer, assume, or pull specifications from external knowledge or other regional variants that are not written on the card. If any spec on the card is tagged [region-dependent], do NOT present it as guaranteed hardware; either omit it or note that availability varies by market.


Do not wrap the JSON in markdown.
Do not add keys outside the specified structure."""


class GeminiUnavailableError(RuntimeError):
    def __init__(self, ai_status: str):
        self.ai_status = ai_status
        super().__init__(f"Gemini is {ai_status}")


class GeminiCircuitBreaker:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._status = None
        self._retry_at = 0.0

    def active_status(self):
        with self._lock:
            if self._status and self._clock() < self._retry_at:
                return self._status
            self._status = None
            self._retry_at = 0.0
            return None

    def record_failure(self, ai_status: str, cooldown_seconds: int):
        with self._lock:
            self._status = ai_status
            self._retry_at = self._clock() + max(0, cooldown_seconds)

    def record_success(self):
        with self._lock:
            self._status = None
            self._retry_at = 0.0

    def reset(self):
        self.record_success()


_gemini_circuit = GeminiCircuitBreaker()


def _status_code(error: Exception):
    for candidate in (
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    ):
        try:
            return int(candidate)
        except (TypeError, ValueError):
            continue
    return None


def _classify_provider_error(error: Exception):
    code = _status_code(error)
    message = str(error).lower()
    error_name = type(error).__name__.lower()

    if code == 429 or any(token in message for token in ("quota", "resource exhausted", "rate limit", "too many requests")):
        return "quota_exhausted", QUOTA_COOLDOWN_SECONDS, "quota"

    if code in (500, 502, 503, 504) or isinstance(error, (TimeoutError, ConnectionError)) or any(
        token in message or token in error_name
        for token in ("timeout", "timed out", "deadline exceeded", "connection", "network", "temporarily unavailable", "service unavailable", "unavailable")
    ):
        return "unavailable", TRANSIENT_COOLDOWN_SECONDS, "transient"

    if code in (400, 401, 403) or any(token in message for token in ("api key", "authentication", "unauthorized", "forbidden", "invalid argument")):
        return "unavailable", CONFIGURATION_COOLDOWN_SECONDS, "configuration"

    return "unavailable", TRANSIENT_COOLDOWN_SECONDS, "provider"


def _build_user_message(shortlist_rows: list[dict], intent: str, user_text: str) -> str:
    cards = []
    for index, row in enumerate(shortlist_rows, 1):
        subs = row.get("scores") or {}
        top_tags = [
            f"{k.capitalize()} {v}/100"
            for k, v in sorted(subs.items(), key=lambda kv: kv[1] or 0, reverse=True)[:2]
            if (v or 0) >= 70
        ]
        card = render_llm_card(
            row["specs"],
            intent,
            score=row.get("score"),
            tags=top_tags,
            is_stretch=row.get("is_stretch", False),
        )
        score = row.get("score", "?")
        cards.append(f"--- PHONE id={row['id']} (scorer rank #{index}, score {score}/100) ---\n{card}")

    return (
        f"Intent: {intent}\n"
        f"Intent meaning: {INTENT_DEFINITIONS.get(intent, '')}\n"
        f"User notes: {user_text or '(none)'}\n\n"
        "Candidates:\n" + "\n\n".join(cards)
    )


def rank(shortlist_rows: list[dict], intent: str, user_text: str) -> dict:
    if client is None:
        raise GeminiUnavailableError("not_configured")

    active_status = _gemini_circuit.active_status()
    if active_status:
        raise GeminiUnavailableError(active_status)

    user_message = _build_user_message(shortlist_rows, intent, user_text)
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=user_message,
            config={"system_instruction": SYSTEM_PROMPT, "temperature": 0.3},
        )
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1].lstrip("json").strip()
        result = json.loads(raw)
    except Exception as error:
        ai_status, cooldown_seconds, category = _classify_provider_error(error)
        _gemini_circuit.record_failure(ai_status, cooldown_seconds)
        LOGGER.warning(
            "Gemini %s failure; deterministic fallback enabled for %s seconds (%s): %s",
            category,
            cooldown_seconds,
            type(error).__name__,
            error,
        )
        raise GeminiUnavailableError(ai_status) from error


    # Enforce Rule 9 deterministically: never leave a [STRETCH] phone at Rank #1
    # when the user provided no custom notes and an in-budget candidate exists.
    picks = result.get("picks") or []
    if not (user_text or "").strip() and len(picks) >= 2:
        stretch_ids = {r["id"] for r in shortlist_rows if r.get("is_stretch")}
        if picks[0].get("id") in stretch_ids:
            first_in_budget = next(
                (i for i, p in enumerate(picks) if p.get("id") not in stretch_ids),
                None,
            )
            if first_in_budget is not None:
                top_pick = picks.pop(first_in_budget)
                picks.insert(0, top_pick)
                for idx, p in enumerate(picks, 1):
                    p["rank"] = idx
                    if idx > 5:
                        p["reason"] = None
                if picks[0].get("ai_score", 0) <= picks[1].get("ai_score", 0):
                    picks[0]["ai_score"] = min(100, picks[1]["ai_score"] + 1)

    _gemini_circuit.record_success()
    return result

