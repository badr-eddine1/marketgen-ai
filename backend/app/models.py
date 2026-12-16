"""Modèle de données (section 7 du cahier des charges).

User, BusinessProfile, Product, Audience, BrandDocument, BrandChunk (RAG), Campaign, Content,
ContentVersion, GenerationLog.
"""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")  # user | admin
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profiles: Mapped[list["BusinessProfile"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class BusinessProfile(Base):
    __tablename__ = "business_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    sector: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    values: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(120), default="")
    tone: Mapped[str] = mapped_column(String(50), default="amical")
    languages: Mapped[list] = mapped_column(JSON, default=lambda: ["fr"])
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    colors: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship(back_populates="profiles")
    products: Mapped[list["Product"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    audiences: Mapped[list["Audience"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    campaigns: Mapped[list["Campaign"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    documents: Mapped[list["BrandDocument"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("business_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="MAD")
    features: Mapped[list] = mapped_column(JSON, default=list)
    image_url: Mapped[str] = mapped_column(String(500), default="")

    profile: Mapped[BusinessProfile] = relationship(back_populates="products")


class Audience(Base):
    __tablename__ = "audiences"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("business_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120), default="Cible principale")
    age_range: Mapped[str] = mapped_column(String(30), default="")
    interests: Mapped[list] = mapped_column(JSON, default=list)
    region: Mapped[str] = mapped_column(String(120), default="")
    language: Mapped[str] = mapped_column(String(20), default="fr")

    profile: Mapped[BusinessProfile] = relationship(back_populates="audiences")


class BrandDocument(Base):
    """Contenu de marque importé (anciens posts, site web, PDF) pour le RAG (IA-3)."""

    __tablename__ = "brand_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("business_profiles.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(20))  # texte | url | pdf | post
    title: Mapped[str] = mapped_column(String(255), default="")
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    raw_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profile: Mapped[BusinessProfile] = relationship(back_populates="documents")
    chunks: Mapped[list["BrandChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class BrandChunk(Base):
    """Extrait vectorisé d'un document de marque."""

    __tablename__ = "brand_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("brand_documents.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[int] = mapped_column(Integer, index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list] = mapped_column(JSON)
    embedding_model: Mapped[str] = mapped_column(String(80), index=True)

    document: Mapped[BrandDocument] = relationship(back_populates="chunks")


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("business_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    objective: Mapped[str] = mapped_column(String(50), default="notoriete")
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # brouillon | active | terminee
    description: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # plan produit par l'agent (IA-8)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profile: Mapped[BusinessProfile] = relationship(back_populates="campaigns")
    contents: Mapped[list["Content"]] = relationship(back_populates="campaign")


class Content(Base):
    __tablename__ = "contents"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("business_profiles.id", ondelete="CASCADE"), index=True
    )
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(30))  # post | slogan | description | script | legende
    platform: Mapped[str] = mapped_column(String(20))  # instagram | facebook | linkedin | tiktok
    language: Mapped[str] = mapped_column(String(20), default="fr")
    objective: Mapped[str] = mapped_column(String(50), default="notoriete")
    body: Mapped[dict] = mapped_column(JSON)  # sortie structurée validée
    status: Mapped[str] = mapped_column(String(20), default="brouillon")  # brouillon|pret|planifie|publie
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    image_url: Mapped[str] = mapped_column(String(500), default="")
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    engagement_pred: Mapped[str | None] = mapped_column(String(20), nullable=True)
    engagement_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    campaign: Mapped[Campaign | None] = relationship(back_populates="contents")
    versions: Mapped[list["ContentVersion"]] = relationship(
        back_populates="content", cascade="all, delete-orphan", order_by="ContentVersion.id"
    )


class ContentVersion(Base):
    __tablename__ = "content_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(
        ForeignKey("contents.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(20), default="ia")  # ia | utilisateur
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    content: Mapped[Content] = relationship(back_populates="versions")


class GenerationLog(Base):
    __tablename__ = "generation_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(80), default="")
    request: Mapped[dict] = mapped_column(JSON)
    prompt: Mapped[str] = mapped_column(Text)
    response: Mapped[str] = mapped_column(Text, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    selected_variant: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="generation")  # generation|juge|plan|image|embedding
    evaluations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StudySession(Base):
    """Une passation de l'étude utilisateurs (critères 8.5 : qualité perçue, juge, gain de temps, SUS)."""

    __tablename__ = "study_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tester: Mapped[str] = mapped_column(String(80))  # prénom ou pseudonyme
    tool_first: Mapped[bool] = mapped_column(default=False)  # ordre des tâches (contrebalancement)
    time_without_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    time_with_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_without: Mapped[str] = mapped_column(Text, default="")
    text_with: Mapped[str] = mapped_column(Text, default="")
    ratings: Mapped[list] = mapped_column(JSON, default=list)  # [{content_id, rating 1-5}]
    sus: Mapped[list] = mapped_column(JSON, default=list)  # 10 réponses de 1 à 5
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
