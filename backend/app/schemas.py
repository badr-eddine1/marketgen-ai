"""Schémas Pydantic des requêtes et réponses de l'API."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Platform = Literal["instagram", "facebook", "linkedin", "tiktok"]
ContentType = Literal["post", "slogan", "description", "script", "legende"]
Objective = Literal["notoriete", "vente", "promotion", "engagement", "lancement"]
Language = Literal["fr", "ar", "en", "darija", "darija_latin"]
Tone = Literal["professionnel", "amical", "humoristique", "luxe", "jeune", "inspirant"]
ContentStatus = Literal["brouillon", "pret", "planifie", "publie"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime


# ---------- Profils ----------
class ProfileBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    sector: str = ""
    description: str = ""
    values: str = ""
    location: str = ""
    tone: Tone = "amical"
    languages: list[Language] = Field(default_factory=lambda: ["fr"])
    logo_url: str = ""
    colors: list[str] = Field(default_factory=list)


class ProfileIn(ProfileBase):
    pass


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    sector: str | None = None
    description: str | None = None
    values: str | None = None
    location: str | None = None
    tone: Tone | None = None
    languages: list[Language] | None = None
    logo_url: str | None = None
    colors: list[str] | None = None


class ProductBase(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    price: float | None = Field(default=None, ge=0)
    currency: str = "MAD"
    features: list[str] = Field(default_factory=list)
    image_url: str = ""


class ProductIn(ProductBase):
    pass


class ProductOut(ProductBase, ORM):
    id: int
    profile_id: int


class AudienceBase(BaseModel):
    name: str = "Cible principale"
    age_range: str = ""
    interests: list[str] = Field(default_factory=list)
    region: str = ""
    language: Language = "fr"


class AudienceIn(AudienceBase):
    pass


class AudienceOut(AudienceBase, ORM):
    id: int
    profile_id: int


class ProfileOut(ProfileBase, ORM):
    id: int
    created_at: datetime
    products: list[ProductOut] = []
    audiences: list[AudienceOut] = []


# ---------- Génération ----------
class GenerateIn(BaseModel):
    profile_id: int
    content_type: ContentType = "post"
    platform: Platform = "instagram"
    objective: Objective = "notoriete"
    language: Language = "fr"
    product_id: int | None = None
    audience_id: int | None = None
    instructions: str = Field(default="", max_length=1000, description="Consigne libre")
    variants: int = Field(default=3, ge=1, le=5)
    use_rag: bool = True
    photo: dict | None = Field(default=None, description="Analyse d'une photo produit (POST /photos/analyze)")


class GeneratedVariant(BaseModel):
    index: int
    body: dict
    char_count: int
    warnings: list[str] = []
    safety: list[str] = []
    score: dict | None = None
    engagement: dict | None = None


class GenerateOut(BaseModel):
    log_id: int
    provider: str
    model: str
    platform: Platform
    content_type: ContentType
    language: Language
    variants: list[GeneratedVariant]
    rag_sources: list[dict] = []
    preferences_used: int = 0


class RegenerateIn(BaseModel):
    instruction: str = Field(min_length=1, max_length=500, description="Ex. « plus court », « plus drôle »")


# ---------- Contenus ----------
class ContentIn(BaseModel):
    profile_id: int
    type: ContentType
    platform: Platform
    language: Language = "fr"
    objective: Objective = "notoriete"
    body: dict
    product_id: int | None = None
    campaign_id: int | None = None
    log_id: int | None = None
    selected_variant: int | None = None
    image_url: str = ""
    status: ContentStatus = "brouillon"
    scheduled_at: datetime | None = None


class ContentUpdate(BaseModel):
    body: dict | None = None
    status: ContentStatus | None = None
    scheduled_at: datetime | None = None
    campaign_id: int | None = None
    is_favorite: bool | None = None
    image_url: str | None = None


class ContentVersionOut(ORM):
    id: int
    body: dict
    source: str
    created_at: datetime


class ContentOut(ORM):
    id: int
    profile_id: int
    campaign_id: int | None
    product_id: int | None
    type: str
    platform: str
    language: str
    objective: str
    body: dict
    status: str
    scheduled_at: datetime | None
    image_url: str = ""
    quality_score: float | None
    score_details: dict | None = None
    engagement_pred: str | None
    engagement_details: dict | None = None
    is_favorite: bool
    created_at: datetime
    updated_at: datetime


# ---------- Visuels ----------
class VisualIn(BaseModel):
    profile_id: int
    platform: Platform = "instagram"
    image_prompt: str = Field(default="", max_length=2000)
    headline: str = Field(default="", max_length=500)
    provider: Literal["template", "pollinations", "openai", "gemini"] | None = None
    base_image: str | None = Field(default=None, description="Photo importée à utiliser comme fond (/media/photos/…)")


class PhotoAnalysisOut(BaseModel):
    photo_url: str
    analysis: dict
    provider: str


class VisualOut(BaseModel):
    path: str
    provider: str
    warning: str = ""


# ---------- Identité de marque (RAG) ----------
class BrandTextIn(BaseModel):
    title: str = Field(default="", max_length=255)
    text: str = Field(min_length=20, max_length=200_000)
    source_type: Literal["texte", "post"] = "texte"


class BrandUrlIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)


class BrandDocumentOut(ORM):
    id: int
    source_type: str
    title: str
    source_url: str
    created_at: datetime
    n_chunks: int = 0
    preview: str = ""


class BrandSearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=500)


# ---------- Campagnes ----------
class CampaignIn(BaseModel):
    profile_id: int
    name: str = Field(min_length=2, max_length=160)
    objective: Objective = "notoriete"
    description: str = ""
    start_date: date | None = None
    end_date: date | None = None


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    objective: Objective | None = None
    description: str | None = None
    status: Literal["brouillon", "active", "terminee"] | None = None
    start_date: date | None = None
    end_date: date | None = None


class CampaignOut(ORM):
    id: int
    profile_id: int
    name: str
    objective: str
    description: str
    status: str
    start_date: datetime | None
    end_date: datetime | None
    plan: dict | None = None
    created_at: datetime
    stats: dict = {}


class PlanRequest(BaseModel):
    profile_id: int
    goal: str = Field(min_length=5, max_length=1000)
    start_date: date | None = None
    duration_days: int = Field(default=14, ge=3, le=60)
    platforms: list[Platform] = Field(default_factory=lambda: ["instagram", "facebook"], min_length=1)
    posts_per_week: int = Field(default=4, ge=1, le=10)
    language: Language = "fr"
    product_id: int | None = None


class PlanApply(PlanRequest):
    plan: dict
    with_visuals: bool = True
