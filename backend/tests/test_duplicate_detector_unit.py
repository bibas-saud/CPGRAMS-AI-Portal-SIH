from app.services.duplicate_detector import (
    FALLBACK_AREA_JACCARD,
    areas_compatible,
    normalize_area,
)


def test_normalize_area_basic():
    assert normalize_area("Sector 24, Peepal Wali Gali!") == "sector 24 peepal wali gali"
    assert normalize_area("MG Road Sector 4") == "mg road sector 4"
    assert normalize_area("MG ROAD SECTOR 4, PUNE") == "mg road sector 4 pune"


def test_normalize_area_none_and_empty():
    assert normalize_area(None) is None
    assert normalize_area("") is None
    assert normalize_area("   ") is None


def test_areas_compatible_exact():
    assert areas_compatible("mg road sector 4", "mg road sector 4") is True


def test_areas_compatible_token_subset():
    # the measured real-world case: one keeps 'sector 24', the other doesn't
    assert areas_compatible(
        "sector 24 peepal wali gali ankheer", "peepal wali gali ankheer"
    ) is True


def test_areas_compatible_disjoint():
    assert areas_compatible("mg road pune", "fc road pune") is False


def test_areas_compatible_cross_city_same_road_rejected():
    # jaccard('mg road pune','mg road bangalore') = 2/4 = 0.5 < 0.6 gate
    assert FALLBACK_AREA_JACCARD > 0.5
    assert areas_compatible("mg road pune", "mg road bangalore") is False


def test_areas_compatible_none_handling():
    assert areas_compatible(None, None) is True
    assert areas_compatible(None, "mg road") is False
    assert areas_compatible("mg road", None) is False
