from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "知更智护"
    database_url: str = "sqlite:///./data/app.db"
    cors_origins: str = "*"

    llm_provider: str = "mock"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 20.0

    crisis_hotline: str = "12356"
    emergency_number: str = "120"
    police_number: str = "110"

    rule_version: str = "2026.12.1"
    knowledge_version: str = "2026.12.1"
    prompt_version: str = "v1"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
