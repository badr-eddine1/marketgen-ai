"""Point d'entrée de l'API MarketGen AI.

Lancer en local : uvicorn app.main:app --reload
Documentation interactive : http://localhost:8000/docs
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.ai.embeddings import get_embedder
from app.ai.llm import get_provider
from app.config import get_settings
from app.database import init_db
from app.ml.engagement import model_info
from app.routers import auth, brand, campaigns, contents, generation, profiles, study

settings = get_settings()
Path(settings.media_dir).mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()  # crée les tables et ajoute les colonnes manquantes
    yield


app = FastAPI(
    title=settings.app_name,
    description="API de génération intelligente de contenu marketing",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(brand.router)
app.include_router(contents.router)
app.include_router(generation.router)
app.include_router(campaigns.router)
app.include_router(study.router)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")


@app.get("/health", tags=["Système"])
def health():
    provider = get_provider()
    try:
        embedder = get_embedder().name
    except Exception as exc:  # clé manquante pour les embeddings distants
        embedder = f"erreur : {exc}"
    meta = model_info() or {}
    xgb = (meta.get("metrics") or {}).get("XGBoost", {})
    return {
        "status": "ok",
        "llm_provider": provider.name,
        "llm_model": provider.model,
        "embedding": embedder,
        "image_provider": settings.image_provider,
        "judge_enabled": settings.judge_enabled,
        "engagement_model": {"trained": bool(meta), "synthetic_data": meta.get("synthetic_data"),
                             "f1_macro": xgb.get("f1_macro"), "roc_auc": xgb.get("roc_auc_ovr"),
                             "n_samples": meta.get("n_samples")},
    }
