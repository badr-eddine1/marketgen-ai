"""Configuration centralisée, lue depuis les variables d'environnement ou le fichier .env."""
from functools import lru_cache
from pathlib import Path

import os

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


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
    # Origines supplémentaires acceptées par motif, ex. les adresses Vercel : https://marketgen.*\.vercel\.app
    cors_origin_regex: str = ""
    # URL publique de l'API, utilisée pour construire les liens vers les images générées.
    # Sur Render, l'adresse publique du service (RENDER_EXTERNAL_URL) est reprise automatiquement.
    public_api_url: str = os.environ.get("RENDER_EXTERNAL_URL", "http://localhost:8000")
    media_dir: str = str(BACKEND_DIR / "media")

    # Fournisseur LLM : mock | openai | gemini | anthropic
    llm_provider: str = "mock"
    llm_model: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    llm_temperature: float = 0.8
    llm_timeout_seconds: float = 90.0

    # Embeddings pour le RAG : local (sans clé) | openai | gemini
    embedding_provider: str = "local"
    rag_top_k: int = 4
    rag_min_score: float = 0.08

    # Visuels : template (sans clé) | pollinations (gratuit, en ligne) | openai | gemini
    image_provider: str = "template"

    # Évaluation automatique par un LLM juge (désactivable pour économiser des appels)
    judge_enabled: bool = True

    # Garde-fous de coûts
    daily_generation_limit: int = 200

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Les hébergeurs (Render…) donnent « postgres:// » : SQLAlchemy attend le pilote psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
