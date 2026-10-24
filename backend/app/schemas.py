"""Schémas Pydantic des requêtes et réponses de l'API."""
from datetime import datetime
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


class GeneratedVariant(BaseModel):
    index: int
    body: dict
    char_count: int
    warnings: list[str] = []


class GenerateOut(BaseModel):
    log_id: int
    provider: str
    model: str
    platform: Platform
    content_type: ContentType
    language: Language
    variants: list[GeneratedVariant]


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


class ContentUpdate(BaseModel):
    body: dict | None = None
    status: ContentStatus | None = None
    scheduled_at: datetime | None = None
    campaign_id: int | None = None
    is_favorite: bool | None = None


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
    quality_score: float | None
    engagement_pred: str | None
    is_favorite: bool
    created_at: datetime
    updated_at: datetime
