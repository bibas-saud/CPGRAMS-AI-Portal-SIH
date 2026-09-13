import time

import pytest

from app.config import settings

pytestmark = pytest.mark.skipif(
    not settings.groq_api_key, reason="GROQ_API_KEY not set"
)

from app.providers.factory import get_llm_provider, get_stt_provider  # noqa: E402

CATEGORY_EXTRACT_TOOL = {
    "type": "function",
    "function": {
        "name": "extract_category",
        "description": "Classify the user's grievance into a known category",
        "parameters": {
            "type": "object",
            "properties": {
                "category_id": {
                    "type": "string",
                    "description": "one of the allowed category ids, or empty string",
                },
                "confidence": {"type": "number", "description": "0.0 to 1.0"},
            },
            "required": ["category_id", "confidence"],
        },
    },
}


def test_live_chat_tool_call():
    out = get_llm_provider().chat(
        [
            {
                "role": "system",
                "content": "You must call extract_category. Allowed category ids: electricity, banking, police.",
            },
            {"role": "user", "content": "There is no electricity in my area since yesterday evening"},
        ],
        tools=[CATEGORY_EXTRACT_TOOL],
        tool_choice={"type": "function", "function": {"name": "extract_category"}},
    )
    assert out["tool_calls"], "expected a forced tool call"
    tc = out["tool_calls"][0]
    assert tc["name"] == "extract_category"
    assert tc["arguments"]["category_id"] in {"electricity", "banking", "police"}
    assert isinstance(tc["arguments"]["confidence"], (int, float))


def _synthesize_wav(path, text: str) -> bytes | None:
    try:
        import pyttsx3

        engine = pyttsx3.init()
        resolved = path.resolve()
        engine.save_to_file(text, str(resolved))
        engine.runAndWait()
        for _ in range(10):
            if resolved.exists() and resolved.stat().st_size > 1000:
                break
            time.sleep(0.3)
        if not resolved.exists():
            return None
        return resolved.read_bytes()
    except Exception:
        return None


def test_live_stt_english(tmp_path):
    text = "This is a test complaint about a power outage in my area since yesterday"
    wav = _synthesize_wav(tmp_path / "stt_probe.wav", text)
    if wav is None:
        pytest.skip("pyttsx3 could not synthesize audio on this machine")
    transcript = get_stt_provider().transcribe(wav, "audio/wav", language="en")
    print(f"\nSTT transcript: {transcript!r}")
    lowered = transcript.lower()
    assert any(
        w in lowered for w in ("power", "outage", "complaint", "area", "yesterday")
    ), f"unexpected transcript: {transcript!r}"
