"""Configuration centralisée, lue depuis les variables d'environnement ou le fichier .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MarketGen AI"
    # SQLite par défaut pour démarrer sans rien installer ; PostgreSQL en production :
    # postgresql+psycopg://user:password@localhost:5432/marketgen
    database_url: str = "sqlite:///./marketgen.db"

    jwt_secret: str = "dev-secret-a-changer-en-production-0123456789"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    cors_origins: str = "http://localhost:3000"

    # Fournisseur LLM : mock | openai | gemini | anthropic
    llm_provider: str = "mock"
    llm_model: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    llm_temperature: float = 0.8
    llm_timeout_seconds: float = 60.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
