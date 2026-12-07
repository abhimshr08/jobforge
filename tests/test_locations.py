from jobforge.locations import matches_country, matches_location, resolve_country


def test_resolve_country_names_and_codes():
    assert resolve_country("Germany") == "DE"
    assert resolve_country("de") == "DE"
    assert resolve_country("Netherlands") == "NL"
    assert resolve_country("United Kingdom") == "GB"
    assert resolve_country("") is None


def test_matches_country_uses_names_codes_and_cities():
    assert matches_country("Berlin, Germany", "DE")
    assert matches_country("Munich", "DE")
    assert matches_country("Amsterdam, NL", "NL")
    assert matches_country("Remote (EU)", "NL") is False
    assert matches_country("Berlin", "NL") is False


def test_matches_location_accepts_comma_separated_parts():
    assert matches_location("Berlin, Munich", "Berlin,Munich")
    assert matches_location("Remote (EU)", "Remote")
    assert not matches_location("Berlin", "Paris")
