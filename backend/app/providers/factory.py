from functools import lru_cache

from app.config import settings
from app.providers.base import LLMProvider, STTProvider
from app.providers.groq_provider import GroqLLMProvider, GroqSTTProvider


@lru_cache(maxsize=1)
def get_llm_provider() -> LLMProvider:
    if settings.llm_provider == "groq":
        return GroqLLMProvider(api_key=settings.groq_api_key, model=settings.llm_model)
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")


@lru_cache(maxsize=1)
def get_stt_provider() -> STTProvider:
    if settings.stt_provider == "groq":
        return GroqSTTProvider(api_key=settings.groq_api_key, model=settings.stt_model)
    raise ValueError(f"Unsupported STT_PROVIDER: {settings.stt_provider}")
