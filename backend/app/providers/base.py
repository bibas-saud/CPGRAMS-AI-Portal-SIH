from abc import ABC, abstractmethod


class ProviderUnavailable(Exception):
    """Raised when a provider call fails even after the built-in retry.

    Call sites catch this and degrade to the templated ``network_error``
    string in the session's language — the failure must never crash the
    process or surface a 500 to the user (Section 5 of AGENT.md).
    """


class LLMProvider(ABC):
    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        tool_choice: str | dict = "auto",
    ) -> dict:
        """Return {"content": str | None, "tool_calls": list | None}."""
        ...


class STTProvider(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, mime_type: str, language: str = "en") -> str:
        """Return the transcript text for the given audio clip."""
        ...
