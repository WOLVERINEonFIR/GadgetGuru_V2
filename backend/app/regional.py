import re

REGIONAL_PATTERNS = (
    "market/region dependent",
    "region dependent",
    "market dependent",
    "varies by market",
    "varies by region",
)

def is_region_dependent(field_raw: str | None, section_raw: str | None = None) -> bool:
    """Returns True if a field has '*' backed by a regional footnote, or inline regional text."""
    f_text = str(field_raw or "").lower()
    s_text = str(section_raw or "").lower()

    # Case 1: Inline note like "Yes (market/region dependent)"
    if any(p in f_text for p in REGIONAL_PATTERNS):
        return True

    # Case 2: Field has '*' and the parent section has a regional footnote
    if "*" in f_text and any(p in s_text for p in REGIONAL_PATTERNS):
        return True

    return False


