"""Country and location helpers for multi-country searching.

Matching is deliberately simple and explainable: a country filter matches an
explicit ISO code when the source provides one, otherwise common country names
and major cities.
"""
from __future__ import annotations

COUNTRY_NAMES = {
    "US": "United States",
    "GB": "United Kingdom",
    "DE": "Germany",
    "NL": "Netherlands",
    "FR": "France",
    "ES": "Spain",
    "IT": "Italy",
    "IE": "Ireland",
    "PT": "Portugal",
    "PL": "Poland",
    "SE": "Sweden",
    "DK": "Denmark",
    "NO": "Norway",
    "FI": "Finland",
    "CH": "Switzerland",
    "AT": "Austria",
    "BE": "Belgium",
    "CA": "Canada",
    "AU": "Australia",
    "IN": "India",
    "SG": "Singapore",
    "AE": "United Arab Emirates",
    "BR": "Brazil",
    "MX": "Mexico",
    "JP": "Japan",
    "KR": "South Korea",
}

COUNTRY_HINTS = {
    "US": ["united states", "usa", "u.s.", "new york", "san francisco", "seattle", "austin",
           "boston", "chicago", "los angeles", "denver", "atlanta", "remote (us)"],
    "GB": ["united kingdom", "uk", "london", "manchester", "edinburgh", "cambridge", "bristol", "leeds"],
    "DE": ["germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "cologne", "köln",
           "frankfurt", "stuttgart", "düsseldorf", "leipzig"],
    "NL": ["netherlands", "holland", "amsterdam", "rotterdam", "utrecht", "eindhoven", "the hague"],
    "FR": ["france", "paris", "lyon", "bordeaux", "toulouse", "nantes"],
    "ES": ["spain", "madrid", "barcelona", "valencia", "seville", "bilbao"],
    "IT": ["italy", "milan", "milano", "rome", "roma", "turin", "torino"],
    "IE": ["ireland", "dublin", "cork", "galway"],
    "PT": ["portugal", "lisbon", "lisboa", "porto"],
    "PL": ["poland", "warsaw", "warszawa", "krakow", "kraków", "wroclaw", "wrocław", "poznan", "poznań"],
    "SE": ["sweden", "stockholm", "gothenburg", "malmö", "malmo"],
    "DK": ["denmark", "copenhagen", "københavn", "aarhus"],
    "NO": ["norway", "oslo", "bergen", "trondheim"],
    "FI": ["finland", "helsinki", "espoo", "tampere"],
    "CH": ["switzerland", "zurich", "zürich", "geneva", "basel", "lausanne"],
    "AT": ["austria", "vienna", "wien", "graz", "salzburg"],
    "BE": ["belgium", "brussels", "bruxelles", "antwerp", "ghent", "leuven"],
    "CA": ["canada", "toronto", "vancouver", "montreal", "montréal", "ottawa", "calgary"],
    "AU": ["australia", "sydney", "melbourne", "brisbane", "perth", "adelaide"],
    "IN": ["india", "bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "pune", "chennai", "gurgaon"],
    "SG": ["singapore"],
    "AE": ["united arab emirates", "uae", "dubai", "abu dhabi"],
    "BR": ["brazil", "brasil", "são paulo", "sao paulo", "rio de janeiro"],
    "MX": ["mexico", "méxico", "mexico city", "guadalajara", "monterrey"],
    "JP": ["japan", "tokyo", "osaka", "kyoto"],
    "KR": ["south korea", "seoul", "busan"],
}

_NAME_TO_CODE = {name.lower(): code for code, name in COUNTRY_NAMES.items()}


def resolve_country(value: str | None) -> str | None:
    """Return an ISO-3166 alpha-2 code when we can infer one."""
    if not value:
        return None
    raw = value.strip()
    if len(raw) == 2 and raw.upper() in COUNTRY_NAMES:
        return raw.upper()
    lowered = raw.lower()
    if lowered in _NAME_TO_CODE:
        return _NAME_TO_CODE[lowered]
    for name, code in _NAME_TO_CODE.items():
        if lowered in name or name in lowered:
            return code
    return raw.upper() if len(raw) == 2 else None


def matches_country(text: str, country: str) -> bool:
    """True if text mentions the requested country, its code, or a major city."""
    if not text:
        return False
    code = resolve_country(country)
    needles: list[str] = []
    if code and code in COUNTRY_HINTS:
        needles.extend(COUNTRY_HINTS[code])
    if code and code in COUNTRY_NAMES:
        needles.append(COUNTRY_NAMES[code].lower())
    if not needles:
        needles.append((code or country).lower())
    haystack = text.lower()
    return any(needle in haystack for needle in needles)


def matches_location(text: str, needle: str) -> bool:
    if not needle:
        return True
    haystack = (text or "").lower()
    return any(part.strip().lower() in haystack for part in needle.split(",") if part.strip())
