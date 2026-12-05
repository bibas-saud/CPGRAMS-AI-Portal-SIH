import io
import json
import time

import openai
from openai import OpenAI

from app.providers.base import LLMProvider, STTProvider, ProviderUnavailable

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

RETRYABLE_ERRORS = (
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
    openai.BadRequestError,  # e.g. too-short audio; retry once then degrade cleanly
    ValueError,  # malformed tool-call JSON -> worth one retry
)

MIME_TO_EXT = {
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/m4a": "m4a",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/flac": "flac",
}

RETRY_DELAY_SECONDS = 1.0
MAX_ATTEMPTS = 2


def _retry_loop(fn):
    """Retry once after ~1s on timeout/429/5xx (Section 5)."""
    last_exc: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            return fn()
        except RETRYABLE_ERRORS as e:
            last_exc = e
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(RETRY_DELAY_SECONDS)
    raise ProviderUnavailable(str(last_exc)) from last_exc


class GroqLLMProvider(LLMProvider):
    def __init__(self, api_key: str, model: str):
        self._client = OpenAI(api_key=api_key, base_url=GROQ_BASE_URL, max_retries=0, timeout=30)
        self._model = model

    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        tool_choice: str | dict = "auto",
    ) -> dict:
        def _call():
            kwargs = {"model": self._model, "messages": messages}
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = tool_choice
            resp = self._client.chat.completions.create(**kwargs)
            msg = resp.choices[0].message
            tool_calls = None
            if getattr(msg, "tool_calls", None):
                tool_calls = [
                    {
                        "name": tc.function.name,
                        "arguments": json.loads(tc.function.arguments or "{}"),
                    }
                    for tc in msg.tool_calls
                ]
            return {"content": msg.content, "tool_calls": tool_calls}

        return _retry_loop(_call)


class GroqSTTProvider(STTProvider):
    def __init__(self, api_key: str, model: str):
        self._client = OpenAI(api_key=api_key, base_url=GROQ_BASE_URL, max_retries=0, timeout=60)
        self._model = model

    def transcribe(self, audio_bytes: bytes, mime_type: str, language: str = "en") -> str:
        ext = MIME_TO_EXT.get(mime_type.lower(), "wav")
        bio = io.BytesIO(audio_bytes)
        bio.name = f"audio.{ext}"

        def _call():
            resp = self._client.audio.transcriptions.create(
                model=self._model,
                file=bio,
                language=language,
            )
            return resp.text or ""

        return _retry_loop(_call)
