import json
from functools import lru_cache
from pathlib import Path

KB_DIR = Path(__file__).parent

CATEGORY_COUNT = 10
SUBCATEGORY_KEY_SHAPE = {"id", "en", "hi"}


def _load(name: str):
    with open(KB_DIR / name, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def categories() -> list[dict]:
    return _load("categories.json")


@lru_cache(maxsize=1)
def targeted_questions() -> dict:
    return _load("targeted_questions.json")


@lru_cache(maxsize=1)
def department_map() -> dict:
    return _load("category_department_map.json")


@lru_cache(maxsize=1)
def priority_rules() -> dict:
    return _load("priority_rules.json")


@lru_cache(maxsize=1)
def strings() -> dict:
    return _load("strings.json")


def category_ids() -> set[str]:
    return {c["id"] for c in categories()}


def category_by_id(category_id: str) -> dict | None:
    for c in categories():
        if c["id"] == category_id:
            return c
    return None


def subcategory_ids(category_id: str) -> set[str]:
    cat = category_by_id(category_id)
    if not cat:
        return set()
    return {s["id"] for s in cat["subcategories"]}


def fields_for(category_id: str) -> list[dict]:
    return targeted_questions().get(category_id, {}).get("fields", [])


def required_fields(category_id: str) -> list[str]:
    return [f["key"] for f in fields_for(category_id) if f.get("required")]


def all_field_keys(category_id: str) -> list[str]:
    return [f["key"] for f in fields_for(category_id)]


def get_department(category_id: str) -> dict:
    return department_map()[category_id]


def get_string(key: str, language: str) -> str:
    return strings()[key][language]


class KnowledgeValidationError(Exception):
    pass


def validate() -> None:
    """Cross-file referential integrity + shape validation (Section 4)."""
    errors: list[str] = []

    cats = categories()
    if len(cats) != CATEGORY_COUNT:
        errors.append(f"expected {CATEGORY_COUNT} categories, got {len(cats)}")
    for c in cats:
        cid = c.get("id")
        if not cid:
            errors.append("category missing id")
            continue
        for key in ("name_en", "name_hi"):
            if not c.get(key):
                errors.append(f"category {cid} missing {key}")
        subs = c.get("subcategories")
        if not isinstance(subs, list) or not subs:
            errors.append(f"category {cid} has no subcategories")
            continue
        seen_sub_ids = set()
        for s in subs:
            if set(s.keys()) != SUBCATEGORY_KEY_SHAPE:
                errors.append(f"category {cid} subcategory keys {sorted(s.keys())} != {sorted(SUBCATEGORY_KEY_SHAPE)}")
            if s.get("id") in seen_sub_ids:
                errors.append(f"category {cid} duplicate subcategory id {s.get('id')}")
            seen_sub_ids.add(s.get("id"))
            for key in ("en", "hi"):
                if not s.get(key):
                    errors.append(f"category {cid} subcategory {s.get('id')} missing {key}")

    ids = {c["id"] for c in cats}
    if len(ids) != len(cats):
        errors.append("duplicate category ids")

    tq = targeted_questions()
    if set(tq.keys()) != ids:
        errors.append(f"targeted_questions keys {set(tq.keys())} != category ids {ids}")
    for cid, spec in tq.items():
        fields = spec.get("fields", [])
        if not fields:
            errors.append(f"category {cid} has no fields")
        keys_seen = set()
        for f in fields:
            for key in ("key", "question_en", "question_hi", "required"):
                if key not in f:
                    errors.append(f"category {cid} field missing '{key}'")
            if f.get("key") in keys_seen:
                errors.append(f"category {cid} duplicate field key {f.get('key')}")
            keys_seen.add(f.get("key"))
        if not any(f.get("required") for f in fields):
            errors.append(f"category {cid} has no required fields")

    dm = department_map()
    if set(dm.keys()) != ids:
        errors.append(f"department_map keys {set(dm.keys())} != category ids {ids}")
    for cid, spec in dm.items():
        if not spec.get("department"):
            errors.append(f"department_map {cid} missing department")
        if not isinstance(spec.get("sla_days"), int) or spec["sla_days"] <= 0:
            errors.append(f"department_map {cid} sla_days must be positive int")

    rules = priority_rules()
    if set(rules.get("base_weight", {}).keys()) != ids:
        errors.append("base_weight keys != category ids")
    for kw_set_name in ("severity_keywords_en", "severity_keywords_hi"):
        kws = rules.get(kw_set_name, {})
        if not kws:
            errors.append(f"{kw_set_name} empty")
        if any(not isinstance(w, int) or w <= 0 for w in kws.values()):
            errors.append(f"{kw_set_name} weights must be positive ints")
    for grp in ("time_decay", "duplicate_boost"):
        if grp not in rules or not rules[grp]:
            errors.append(f"priority_rules missing {grp}")

    s = strings()
    for key in ("greeting", "confirmed", "network_error", "pick_category"):
        if key not in s or "en" not in s.get(key, {}) or "hi" not in s.get(key, {}):
            errors.append(f"strings missing bilingual '{key}'")
    for lang in ("en", "hi"):
        if lang in s.get("confirmed", {}):
            for token in ("{id}", "{dept}", "{sla}"):
                if token not in s["confirmed"][lang]:
                    errors.append(f"strings confirmed[{lang}] missing {token}")

    if errors:
        raise KnowledgeValidationError("; ".join(errors))
