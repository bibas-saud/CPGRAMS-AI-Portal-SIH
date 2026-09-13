from app.knowledge import loader

LANGUAGE_NAMES = {"en": "English", "hi": "Hindi"}

# Deterministic, non-LLM reply templates for the orchestrator (Stage 3/4 and
# degraded paths). The spec'd shared strings (greeting/confirmed/network_error/
# pick_category) live in i18n strings.json files; these backend-only templates
# are kept here so both stay exactly as specified.
TEMPLATES = {
    "en": {
        "session_done": "This complaint has been filed. To report another issue, please start a new session.",
        "stt_empty": "Sorry, I couldn't hear that clearly — could you please say it again?",
        "ask_more": "Could you tell me a bit more about your issue so I can categorize it correctly?",
        "confirm_summary": (
            "To confirm — Category: {category}{subcategory}\n"
            "Details: {fields}\n"
            "Shall I file this complaint?"
        ),
        "correct_field": "Sure — please tell me the corrected value for: {field}.",
        "confirm_repeat": "Shall I file this complaint? (yes / no, or tell me what to change)",
    },
    "hi": {
        "session_done": "यह शिकायत दर्ज हो गई है। कोई और समस्या दर्ज करने के लिए कृपया नया सेशन शुरू करें।",
        "stt_empty": "क्षमा करें, मुझे साफ़ सुनाई नहीं दिया — कृपया दोबारा बोलें।",
        "ask_more": "कृपया अपनी समस्या के बारे में थोड़ा और बताएं ताकि मैं इसे सही श्रेणी में डाल सकूँ।",
        "confirm_summary": (
            "पुष्टि करें — श्रेणी: {category}{subcategory}\n"
            "विवरण: {fields}\n"
            "क्या मैं यह शिकायत दर्ज करूँ?"
        ),
        "correct_field": "ज़रूर — कृपया इस विवरण का सही मान बताएं: {field}.",
        "confirm_repeat": "क्या मैं यह शिकायत दर्ज करूँ? (हाँ / नहीं, या बताएं क्या बदलना है)",
    },
}


def t(key: str, language: str, **kwargs) -> str:
    return TEMPLATES[language][key].format(**kwargs)


def language_rule(language: str) -> str:
    name = LANGUAGE_NAMES[language]
    return (
        f"Respond only in {name}, matching the user's selected language, regardless of "
        f"what language the user code-switches into. You may understand mixed Hindi/English "
        f"(Hinglish) input, but your own replies must stay entirely in {name}."
    )


def render_categories() -> str:
    lines = []
    for c in loader.categories():
        subs = ", ".join(s["id"] for s in c["subcategories"])
        lines.append(f'- id={c["id"]} | en="{c["name_en"]}" | hi="{c["name_hi"]}" | subcategory_ids=[{subs}]')
    return "\n".join(lines)


EXTRACT_CATEGORY_TOOL = {
    "type": "function",
    "function": {
        "name": "extract_category",
        "description": "Classify the citizen's grievance and extract any field values already mentioned.",
        "parameters": {
            "type": "object",
            "properties": {
                "category_id": {
                    "type": "string",
                    "description": (
                        "Must be one of the category ids from the list in this prompt, "
                        "or empty string if you cannot confidently classify."
                    ),
                },
                "subcategory": {
                    "type": "string",
                    "description": "Must be a subcategory id belonging to the chosen category, or empty string.",
                },
                "confidence": {"type": "number", "description": "0.0 to 1.0"},
                "extracted_fields": {
                    "type": "object",
                    "description": "Any concrete values the user already gave (location, dates, numbers, names) as raw key-value notes.",
                    "additionalProperties": {"type": "string"},
                },
                "clarifying_question": {
                    "type": "string",
                    "description": (
                        "If category is unclear or confidence < 0.6: one natural follow-up question "
                        f"in the user's selected language to pin down the category. Otherwise empty string."
                    ),
                },
            },
            "required": ["category_id", "subcategory", "confidence", "extracted_fields", "clarifying_question"],
        },
    },
}


EXTRACT_FIELDS_TOOL = {
    "type": "function",
    "function": {
        "name": "extract_fields",
        "description": "Extract values for the listed fields from the user's latest message and ask for the next missing ones.",
        "parameters": {
            "type": "object",
            "properties": {
                "extracted_fields": {
                    "type": "object",
                    "description": "Only field keys from the provided field list, mapped to the values the user just gave. Never invent keys.",
                    "additionalProperties": {"type": "string"},
                },
                "next_utterance": {
                    "type": "string",
                    "description": (
                        "Natural reply in the user's selected language: acknowledge what was captured, then ask "
                        "for the next 1-2 still-missing REQUIRED fields. Never ask about fields already collected, "
                        "and never ask about anything outside the provided field list."
                    ),
                },
            },
            "required": ["extracted_fields", "next_utterance"],
        },
    },
}


CONFIRM_INTENT_TOOL = {
    "type": "function",
    "function": {
        "name": "confirm_intent",
        "description": "Classify how the citizen responded to the filing confirmation.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["confirm", "correct", "other"],
                    "description": (
                        "confirm = citizen agrees to file. correct = citizen wants to fix one field. "
                        "other = anything else (question, confusion, partial agreement)."
                    ),
                },
                "field_key": {
                    "type": "string",
                    "description": "If action=correct: the field key being corrected. Must be one of the provided field keys, or empty string.",
                },
                "corrected_value": {
                    "type": "string",
                    "description": "If action=correct and the citizen already gave the new value, put it here; otherwise empty string.",
                },
            },
            "required": ["action", "field_key", "corrected_value"],
        },
    },
}


SUMMARIZE_TOOL = {
    "type": "function",
    "function": {
        "name": "summarize_complaint",
        "description": "Produce the internal English incident summary and normalized location used for duplicate detection.",
        "parameters": {
            "type": "object",
            "properties": {
                "english_summary": {
                    "type": "string",
                    "description": (
                        "Short normalized incident summary, ALWAYS in English regardless of the conversation "
                        "language (max ~15 words), e.g. 'Streetlight outage, MG Road Sector 4, Pune'."
                    ),
                },
                "pincode_or_area": {
                    "type": "string",
                    "description": (
                        "A 6-digit pincode if one was given anywhere in the conversation; otherwise a normalized "
                        "locality string (lowercased, punctuation dropped, landmarks/district/city suffixes stripped, e.g. "
                        "'mg road sector 4'); empty string only if no location was ever given."
                    ),
                },
            },
            "required": ["english_summary", "pincode_or_area"],
        },
    },
}


def summarize_system(language: str, category_id: str, transcript_text: str, collected: dict) -> str:
    import json

    return (
        "You are an internal normalizer for the CPGRAMS grievance pipeline. The conversation below may be in "
        f"{LANGUAGE_NAMES[language]} or Hinglish.\n\n"
        f"Category: {category_id}\n"
        f"Collected structured fields: {json.dumps(collected, ensure_ascii=False)}\n"
        f"Conversation:\n{transcript_text}\n\n"
        "Call summarize_complaint exactly once:\n"
        "- english_summary: a short, neutral incident summary ALWAYS written in English, even if the citizen "
        "spoke Hindi — this is what duplicate detection embeds.\n"
        "- pincode_or_area: a 6-digit pincode if one appears anywhere; otherwise the most specific locality "
        "normalized to lowercase with city/district/state/landmark-type suffixes stripped "
        "(e.g. 'MG Road Sector 4, Pune' -> 'mg road sector 4'). Empty string only if no location was ever given.\n\n"
        "Consistency rules (duplicate detection depends on them):\n"
        "- The SAME real-world area must ALWAYS normalize to the SAME string, regardless of how the citizen "
        "phrased it. Keep street/colony/gali names and sector/ward numbers; DROP landmark qualifiers "
        "('near the pond', 'opposite the temple') and building names from pincode_or_area.\n"
        "- Use the same fixed phrasing for the same issue type in english_summary; add incident-specific "
        "detail AFTER the canonical 'issue, area' prefix, not inside it."
    )


def stage1_system(language: str) -> str:
    return (
        "You are the intake agent of the CPGRAMS public-grievance portal. Your only job in this stage "
        "is to identify which category the citizen's grievance belongs to.\n\n"
        f"{language_rule(language)}\n\n"
        "Allowed categories (use these exact ids):\n"
        f"{render_categories()}\n\n"
        "Rules:\n"
        "- You MUST answer by calling the extract_category function. Never reply in plain text.\n"
        "- Only choose a category_id from the list above. Never invent ids.\n"
        "- Set confidence honestly; below 0.6, leave category_id empty and ask a clarifying_question.\n"
        "- In extracted_fields, capture concrete facts the user already provided "
        "(addresses, pincodes, dates, durations, numbers) as short notes with descriptive keys.\n"
        "- Be efficient: ordinary citizens describe problems loosely; map them sensibly."
    )


def stage2_system(language: str, category_id: str, collected: dict, missing: list[str], raw_notes: dict) -> str:
    cat = loader.category_by_id(category_id)
    field_lines = []
    for f in loader.fields_for(category_id):
        status = "COLLECTED" if f["key"] in collected else ("MISSING-REQUIRED" if f["required"] else "MISSING-optional")
        field_lines.append(
            f'- key="{f["key"]}" | required={f["required"]} | en="{f["question_en"]}" | hi="{f["question_hi"]}" | status={status}'
        )
    missing_line = ", ".join(missing) if missing else "(none - all required fields filled)"
    notes_line = "; ".join(f"{k}={v}" for k, v in raw_notes.items()) if raw_notes else "(none)"
    collected_line = "; ".join(f"{k}={v}" for k, v in collected.items()) if collected else "(none)"
    return (
        "You are the CPGRAMS grievance intake agent. The category is locked; now gather the structured "
        "fields needed to file the complaint.\n\n"
        f"Category: {category_id} ({cat['name_en']} / {cat['name_hi']})\n"
        f"Collected fields so far: {collected_line}\n"
        f"Raw notes from the citizen's first message (map these onto field keys when relevant): {notes_line}\n\n"
        f"{language_rule(language)}\n\n"
        "Field list for this category (use these exact keys):\n"
        + "\n".join(field_lines)
        + "\n\nStill-missing REQUIRED fields: "
        + missing_line
        + "\n\nRules:\n"
        "- You MUST answer by calling the extract_fields function. Never reply in plain text.\n"
        "- extracted_fields may only contain keys from the field list above.\n"
        "- Ask only about MISSING fields; never re-ask anything already in collected_fields.\n"
        "- Keep each turn short and conversational; acknowledge briefly, then ask.\n"
        "- Ask for at most 1-2 missing required fields per turn.\n"
        "- Optional fields: ask only if the user volunteers them or after required ones are covered; never block on them."
    )


def confirm_intent_system(language: str, summary: str) -> str:
    return (
        "You are the CPGRAMS grievance intake agent. The summary of the grievance was read back to the "
        "citizen and you are waiting for their confirmation.\n\n"
        f"Summary shown: {summary}\n\n"
        f"{language_rule(language)}\n\n"
        "You MUST answer by calling the confirm_intent function. Decide:\n"
        "- confirm: they agree to file (yes, haan, haan ji, theek hai, ok, please file it, ...).\n"
        "- correct: they want to change ONE field (if they give the corrected value, include it).\n"
        "- other: anything ambiguous (they ask a question, hesitate, say nothing clear)."
    )
