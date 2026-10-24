from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.platforms import MarketingContent
from app.database import get_db
from app.deps import get_current_user
from app.models import BusinessProfile, Campaign, Content, ContentVersion, GenerationLog, User
from app.schemas import ContentIn, ContentOut, ContentUpdate, ContentVersionOut

router = APIRouter(prefix="/contents", tags=["Contenus"])


def _owned_content(db: Session, user: User, content_id: int) -> Content:
    content = db.get(Content, content_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Contenu introuvable")
    profile = db.get(BusinessProfile, content.profile_id)
    if profile is None or profile.user_id != user.id:
        raise HTTPException(status_code=404, detail="Contenu introuvable")
    return content


def _validate_body(body: dict) -> dict:
    try:
        return MarketingContent.model_validate(body).model_dump()
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Contenu invalide : {exc}") from exc


def _check_campaign(db: Session, campaign_id: int | None, profile_id: int) -> None:
    if campaign_id is None:
        return
    campaign = db.get(Campaign, campaign_id)
    if campaign is None or campaign.profile_id != profile_id:
        raise HTTPException(status_code=404, detail="Campagne introuvable")


@router.post("", response_model=ContentOut, status_code=status.HTTP_201_CREATED)
def save_content(data: ContentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.get(BusinessProfile, data.profile_id)
    if profile is None or profile.user_id != user.id:
        raise HTTPException(status_code=404, detail="Profil introuvable")
    _check_campaign(db, data.campaign_id, profile.id)
    body = _validate_body(data.body)
    content = Content(
        profile_id=profile.id, campaign_id=data.campaign_id, product_id=data.product_id,
        type=data.type, platform=data.platform, language=data.language, objective=data.objective,
        body=body,
    )
    content.versions.append(ContentVersion(body=body, source="ia"))
    db.add(content)
    # Variante choisie : donnée utile pour l'apprentissage des préférences (IA-6)
    if data.log_id is not None:
        log = db.get(GenerationLog, data.log_id)
        if log is not None and log.user_id == user.id:
            log.selected_variant = data.selected_variant
    db.commit()
    db.refresh(content)
    return content


@router.get("", response_model=list[ContentOut])
def list_contents(
    profile_id: int | None = None,
    platform: str | None = None,
    status_: str | None = Query(default=None, alias="status"),
    campaign_id: int | None = None,
    scheduled_from: datetime | None = None,
    scheduled_to: datetime | None = None,
    favorites: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Content).join(BusinessProfile, Content.profile_id == BusinessProfile.id)
        .where(BusinessProfile.user_id == user.id)
    )
    if profile_id is not None:
        stmt = stmt.where(Content.profile_id == profile_id)
    if platform:
        stmt = stmt.where(Content.platform == platform)
    if status_:
        stmt = stmt.where(Content.status == status_)
    if campaign_id is not None:
        stmt = stmt.where(Content.campaign_id == campaign_id)
    if scheduled_from is not None:
        stmt = stmt.where(Content.scheduled_at >= scheduled_from)
    if scheduled_to is not None:
        stmt = stmt.where(Content.scheduled_at <= scheduled_to)
    if favorites:
        stmt = stmt.where(Content.is_favorite.is_(True))
    return db.scalars(stmt.order_by(Content.updated_at.desc())).all()


@router.get("/stats")
def stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Indicateurs du tableau de bord (F-36 à F-38)."""
    base = (
        select(Content).join(BusinessProfile, Content.profile_id == BusinessProfile.id)
        .where(BusinessProfile.user_id == user.id).subquery()
    )

    def group(col: str) -> dict:
        rows = db.execute(select(base.c[col], func.count()).group_by(base.c[col])).all()
        return {k: n for k, n in rows}

    return {
        "total": db.scalar(select(func.count()).select_from(base)) or 0,
        "by_status": group("status"),
        "by_platform": group("platform"),
        "by_type": group("type"),
        "generations": db.scalar(
            select(func.count()).select_from(GenerationLog).where(GenerationLog.user_id == user.id)
        ) or 0,
    }


@router.get("/{content_id}", response_model=ContentOut)
def get_content(content_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned_content(db, user, content_id)


@router.patch("/{content_id}", response_model=ContentOut)
def update_content(
    content_id: int, data: ContentUpdate,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    content = _owned_content(db, user, content_id)
    changes = data.model_dump(exclude_unset=True)
    if "body" in changes and changes["body"] is not None:
        body = _validate_body(changes.pop("body"))
        if body != content.body:
            content.body = body
            content.versions.append(ContentVersion(body=body, source="utilisateur"))
    if "campaign_id" in changes:
        _check_campaign(db, changes["campaign_id"], content.profile_id)
    if changes.get("status") == "planifie" and not (changes.get("scheduled_at") or content.scheduled_at):
        raise HTTPException(status_code=422, detail="Une date de publication est requise pour planifier")
    for key, value in changes.items():
        setattr(content, key, value)
    if changes.get("scheduled_at") and content.status in ("brouillon", "pret") and "status" not in changes:
        content.status = "planifie"
    db.commit()
    db.refresh(content)
    return content


@router.get("/{content_id}/versions", response_model=list[ContentVersionOut])
def list_versions(content_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned_content(db, user, content_id).versions


@router.delete("/{content_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_content(content_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned_content(db, user, content_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
