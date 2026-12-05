from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    llm_provider: str = "groq"
    llm_model: str = "openai/gpt-oss-120b"
    groq_api_key: str = ""
    stt_provider: str = "groq"
    stt_model: str = "whisper-large-v3"
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_backend: str = "auto"  # auto | hash (hash skips PyTorch)
    supported_languages: str = "en,hi"
    cors_origins: str = ""  # extra comma-separated origins, e.g. a custom domain
    officer_passcode: str = ""  # required to unlock /officer/*; empty => 503
    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/cpgrams"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def languages(self) -> list[str]:
        return [lang.strip() for lang in self.supported_languages.split(",") if lang.strip()]


settings = Settings()
