"""Point d'entrée de l'API MarketGen AI.

Lancer en local : uvicorn app.main:app --reload
Documentation interactive : http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.llm import get_provider
from app.config import get_settings
from app.database import Base, engine
from app.routers import auth, contents, generation, profiles

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Création automatique des tables (suffisant pour le MVP ; Alembic possible ensuite)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    description="API de génération intelligente de contenu marketing",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(contents.router)
app.include_router(generation.router)


@app.get("/health", tags=["Système"])
def health():
    provider = get_provider()
    return {"status": "ok", "llm_provider": provider.name, "llm_model": provider.model}
