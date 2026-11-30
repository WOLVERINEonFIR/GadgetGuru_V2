import { enrichGadget, normalizePhoneGadget } from "./gadgetData";
const PRIORITY_TO_INTENT = {
  balanced: "everyday_value",
  gaming: "performance_gaming",
  camera: "camera_creation",
  battery: "battery_endurance",
  display: "media_productivity",
  design: "design_durability",
};

const VALID_INTENTS = new Set([
  "everyday_value",
  "performance_gaming",
  "camera_creation",
  "battery_endurance",
  "media_productivity",
  "design_durability",
]);

export function priorityToIntent(priority) {
  const normalized = String(priority || "").trim().toLowerCase();

  if (VALID_INTENTS.has(normalized)) {
    return normalized;
  }

  return PRIORITY_TO_INTENT[normalized] || "everyday_value";
}


export function adaptRecommendation(response) {
  const picks = Array.isArray(response?.picks) ? response.picks : [];
  const summary = response?.summary || "";
  const aiStatus = response?.ai_status || "available";

  return picks.map((pick, index) => {
    const raw = {
      id: pick.id,
      _id: String(pick.id),
      ...(pick.specs || {}),
      brand: pick.brand,
      model_name: pick.model_name,
      name: pick.model_name,
      price_inr: pick.price_min_inr,
      retailer_urls: pick.retailer_urls,
    };

    const gadget = enrichGadget(normalizePhoneGadget(raw, index));

    return {
      ...gadget,
      rank: pick.rank,
      specScore: pick.score,
      aiScore: pick.ai_score,
      reason: pick.reason || "",
      summary,
      aiStatus,
      stretch: pick.is_stretch === true,
    };
  });
}


