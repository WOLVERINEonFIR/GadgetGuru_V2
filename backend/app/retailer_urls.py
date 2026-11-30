from urllib.parse import quote_plus


def _normalized_phone_name(brand: object, model_name: object) -> str:
    normalized_brand = " ".join(str(brand or "").split())
    normalized_model = " ".join(str(model_name or "").split())
    if not normalized_brand:
        return normalized_model
    if normalized_model.lower().startswith(normalized_brand.lower()):
        return normalized_model
    return " ".join(part for part in (normalized_brand, normalized_model) if part)


def retailer_search_urls(brand: object, model_name: object) -> dict[str, str | None]:
    phone_name = _normalized_phone_name(brand, model_name)
    if not phone_name:
        return {"amazon_india": None, "flipkart": None}

    encoded_name = quote_plus(phone_name)
    return {
        "amazon_india": f"https://www.amazon.in/s?k={encoded_name}",
        "flipkart": f"https://www.flipkart.com/search?q={encoded_name}",
    }
