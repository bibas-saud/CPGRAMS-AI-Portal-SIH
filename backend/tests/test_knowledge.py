import pytest

from app.knowledge import loader
from app.knowledge.loader import KnowledgeValidationError


def test_loader_validate_passes():
    loader.validate()


def test_categories_shape():
    cats = loader.categories()
    assert len(cats) == 10
    expected_ids = {
        "pension", "banking", "income_tax", "railways", "police",
        "municipal", "electricity", "pds", "labour", "passport",
    }
    assert loader.category_ids() == expected_ids
    for c in cats:
        assert set(c.keys()) == {"id", "name_en", "name_hi", "subcategories"}
        assert c["name_en"] and c["name_hi"]
        assert 3 <= len(c["subcategories"]) <= 5
        for s in c["subcategories"]:
            assert set(s.keys()) == {"id", "en", "hi"}
            assert s["en"] and s["hi"]


def test_targeted_questions_covers_all_categories():
    ids = loader.category_ids()
    tq = loader.targeted_questions()
    assert set(tq.keys()) == ids
    for cid, spec in tq.items():
        keys = [f["key"] for f in spec["fields"]]
        assert len(keys) == len(set(keys)), f"{cid} duplicate field keys"
        for f in spec["fields"]:
            assert set(f.keys()) == {"key", "question_en", "question_hi", "required"}
            assert isinstance(f["required"], bool)
            assert f["question_en"] and f["question_hi"]


def test_required_fields_match_spec():
    # Spot-check required keys straight from AGENT.md Section 4.2
    assert loader.required_fields("electricity") == ["location", "duration"]
    assert loader.required_fields("banking") == ["bank_name", "when_occurred"]
    assert loader.required_fields("income_tax") == ["issue_since"]
    assert loader.required_fields("railways") == ["train_and_date", "station"]
    assert loader.required_fields("police") == ["location", "date_time"]
    assert loader.required_fields("municipal") == ["location", "issue_since"]
    assert loader.required_fields("pds") == ["shop_or_area", "issue_since"]
    assert loader.required_fields("labour") == ["employer", "workplace_location", "issue_since"]
    assert loader.required_fields("passport") == ["passport_office", "applied_on"]
    assert loader.required_fields("pension") == ["department", "issue_since"]


def test_department_map_covers_all_categories():
    ids = loader.category_ids()
    dm = loader.department_map()
    assert set(dm.keys()) == ids
    for cid, spec in dm.items():
        assert spec["department"]
        assert isinstance(spec["sla_days"], int) and spec["sla_days"] > 0
    assert dm["police"]["sla_days"] == 7
    assert dm["electricity"]["sla_days"] == 5
    assert dm["income_tax"]["sla_days"] == 30


def test_priority_rules_covers_all_categories():
    rules = loader.priority_rules()
    assert set(rules["base_weight"].keys()) == loader.category_ids()
    assert rules["base_weight"]["police"] == 9
    assert rules["base_weight"]["income_tax"] == 3
    assert rules["severity_keywords_en"]["fraud"] == 7
    assert rules["severity_keywords_hi"]["धोखाधड़ी"] == 7
    assert rules["time_decay"] == {"points_per_day_waiting": 0.5, "max_time_points": 15}
    assert rules["duplicate_boost"] == {"points_per_linked_complaint": 4, "max_duplicate_points": 20}


def test_strings_bilingual_and_templates():
    s = loader.strings()
    for key in ("greeting", "confirmed", "network_error", "pick_category"):
        assert set(s[key].keys()) == {"en", "hi"}
        assert s[key]["en"] and s[key]["hi"]
    assert "{id}" in s["confirmed"]["en"] and "{dept}" in s["confirmed"]["en"] and "{sla}" in s["confirmed"]["en"]
    assert "{id}" in s["confirmed"]["hi"] and "{dept}" in s["confirmed"]["hi"] and "{sla}" in s["confirmed"]["hi"]


def test_subcategory_lookup_helpers():
    assert "card_fraud" in loader.subcategory_ids("banking")
    assert loader.subcategory_ids("nonexistent") == set()
    assert loader.category_by_id("pds")["name_en"] == "Public Distribution System (Ration)"
    assert loader.category_by_id("nope") is None


def test_get_string_and_department():
    assert loader.get_string("greeting", "en") == "Hello, what is your complaint?"
    assert loader.get_string("greeting", "hi") == "नमस्ते, आपकी शिकायत क्या है?"
    assert loader.get_department("police")["department"] == "State Police Grievance Cell"
    with pytest.raises(KeyError):
        loader.get_department("unknown")
