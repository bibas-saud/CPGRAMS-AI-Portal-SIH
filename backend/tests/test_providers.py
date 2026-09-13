import math
from types import SimpleNamespace

import httpx
import openai
import pytest


def _client_err(status: int):
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(status, request=req)
    if status == 429:
        return openai.RateLimitError("rate limited", response=resp, body=None)
    return openai.InternalServerError("boom", response=resp, body=None)


def _tool_call_response(name="extract_category", args='{"category_id": "electricity", "confidence": 0.9}'):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[SimpleNamespace(function=SimpleNamespace(name=name, arguments=args))],
                )
            )
        ]
    )


def _content_response(text: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text, tool_calls=None))]
    )


def test_chat_parses_tool_calls(monkeypatch):
    from app.providers.groq_provider import GroqLLMProvider

    p = GroqLLMProvider("k", "test-model")
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return _tool_call_response()

    monkeypatch.setattr(p._client.chat.completions, "create", fake_create)
    out = p.chat([{"role": "user", "content": "hi"}], tools=[{"x": 1}], tool_choice="required")

    assert out["content"] is None
    assert out["tool_calls"][0]["name"] == "extract_category"
    assert out["tool_calls"][0]["arguments"]["category_id"] == "electricity"
    assert captured["model"] == "test-model"
    assert captured["tools"] == [{"x": 1}]
    assert captured["tool_choice"] == "required"


def test_chat_content_only(monkeypatch):
    from app.providers.groq_provider import GroqLLMProvider

    p = GroqLLMProvider("k", "test-model")
    monkeypatch.setattr(
        p._client.chat.completions,
        "create",
        lambda **kwargs: _content_response("hello"),
    )
    out = p.chat([{"role": "user", "content": "hi"}])
    assert out == {"content": "hello", "tool_calls": None}


def test_chat_recovers_after_transient_failure(monkeypatch):
    from app.providers.groq_provider import GroqLLMProvider

    p = GroqLLMProvider("k", "test-model")
    state = {"n": 0}

    def fake_create(**kwargs):
        state["n"] += 1
        if state["n"] == 1:
            raise _client_err(429)
        return _tool_call_response()

    monkeypatch.setattr(p._client.chat.completions, "create", fake_create)
    out = p.chat([{"role": "user", "content": "hi"}], tools=[{"x": 1}])
    assert state["n"] == 2
    assert out["tool_calls"]


def test_chat_raises_after_two_failures(monkeypatch):
    from app.providers.base import ProviderUnavailable
    from app.providers.groq_provider import GroqLLMProvider

    p = GroqLLMProvider("k", "test-model")
    state = {"n": 0}

    def fake_create(**kwargs):
        state["n"] += 1
        raise _client_err(429)

    monkeypatch.setattr(p._client.chat.completions, "create", fake_create)
    with pytest.raises(ProviderUnavailable):
        p.chat([{"role": "user", "content": "hi"}], tools=[{"x": 1}])
    assert state["n"] == 2


def test_chat_malformed_tool_json_retries_then_raises(monkeypatch):
    from app.providers.base import ProviderUnavailable
    from app.providers.groq_provider import GroqLLMProvider

    p = GroqLLMProvider("k", "test-model")
    calls = []

    def fake_create(**kwargs):
        calls.append(1)
        if len(calls) == 1:
            return _tool_call_response(args="{not valid json")
        raise _client_err(500)

    monkeypatch.setattr(p._client.chat.completions, "create", fake_create)
    with pytest.raises(ProviderUnavailable):
        p.chat([{"role": "user", "content": "hi"}], tools=[{"x": 1}])
    assert len(calls) == 2


def test_transcribe_passes_language_and_extension(monkeypatch):
    from app.providers.groq_provider import GroqSTTProvider

    p = GroqSTTProvider("k", "whisper-large-v3")
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(text="namaste")

    monkeypatch.setattr(p._client.audio.transcriptions, "create", fake_create)
    out = p.transcribe(b"abc", "audio/webm", language="hi")

    assert out == "namaste"
    assert captured["file"].name.endswith(".webm")
    assert captured["language"] == "hi"
    assert captured["model"] == "whisper-large-v3"


def test_transcribe_retries_and_raises(monkeypatch):
    from app.providers.base import ProviderUnavailable
    from app.providers.groq_provider import GroqSTTProvider

    p = GroqSTTProvider("k", "whisper-large-v3")
    state = {"n": 0}

    def fake_create(**kwargs):
        state["n"] += 1
        raise _client_err(500)

    monkeypatch.setattr(p._client.audio.transcriptions, "create", fake_create)
    with pytest.raises(ProviderUnavailable):
        p.transcribe(b"abc", "audio/wav")
    assert state["n"] == 2


def test_factory_returns_groq_providers():
    from app.providers import factory
    from app.providers.groq_provider import GroqLLMProvider, GroqSTTProvider

    assert isinstance(factory.get_llm_provider(), GroqLLMProvider)
    assert isinstance(factory.get_stt_provider(), GroqSTTProvider)


def test_factory_unknown_provider(monkeypatch):
    from app.providers import factory

    factory.get_llm_provider.cache_clear()
    monkeypatch.setattr("app.config.settings.llm_provider", "does_not_exist")
    with pytest.raises(ValueError):
        factory.get_llm_provider()
    factory.get_llm_provider.cache_clear()
    monkeypatch.undo()
    factory.get_llm_provider.cache_clear()


def test_embed_text_returns_normalized_384_vector():
    from app.services.embeddings import embed_text

    v = embed_text("Streetlight outage, MG Road Sector 4, Pune")
    assert len(v) == 384
    norm = math.sqrt(sum(x * x for x in v))
    assert norm == pytest.approx(1.0, abs=1e-5)


def test_embed_text_semantic_similarity():
    from app.services.embeddings import embed_text

    def cos(a, b):
        return sum(x * y for x, y in zip(a, b))

    v1 = embed_text("Streetlight not working on MG Road")
    v2 = embed_text("Street light outage at MG Road Sector 4")
    v3 = embed_text("Bank deducted wrong charges from my account")

    sim_same = cos(v1, v2)
    sim_diff = cos(v1, v3)
    assert sim_same > 0.6
    assert sim_same > sim_diff
