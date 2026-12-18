import csv
import io
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.judge import evaluate
from app.ai.llm import get_judge_providers, get_provider
from app.ai.platforms import MarketingContent
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models import BusinessProfile, Campaign, Content, ContentVersion, GenerationLog, User
from app.schemas import ContentIn, ContentOut, ContentUpdate, ContentVersionOut
from app.services import build_context, make_visual, predict_engagement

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


def _refresh_engagement(content: Content) -> None:
    eng = predict_engagement(content.body, content.platform, content.scheduled_at, content_type=content.type)
    content.engagement_details = eng
    content.engagement_pred = eng["label"] if eng else None


def _owned_query(user: User):
    return (select(Content).join(BusinessProfile, Content.profile_id == BusinessProfile.id)
            .where(BusinessProfile.user_id == user.id))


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
        body=body, image_url=data.image_url, status=data.status, scheduled_at=data.scheduled_at,
    )
    content.versions.append(ContentVersion(body=body, source="ia"))
    # Reprend les évaluations calculées à la génération (évite un nouvel appel au juge)
    if data.log_id is not None:
        log = db.get(GenerationLog, data.log_id)
        if log is not None and log.user_id == user.id:
            log.selected_variant = data.selected_variant  # signal de préférence (IA-6)
            for ev in log.evaluations or []:
                if ev.get("index") == data.selected_variant:
                    content.score_details = ev.get("score")
                    content.quality_score = (ev.get("score") or {}).get("total")
                    break
    _refresh_engagement(content)
    db.add(content)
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
    stmt = _owned_query(user)
    if profile_id is not None:
        stmt = stmt.where(Content.profile_id == profile_id)
    if platform:
        stmt = stmt.where(Content.platform == platform)
    if status_:
        stmt = stmt.where(Content.status == status_)
    if campaign_id is not None:
        stmt = stmt.where(Content.campaign_id == campaign_id)
    if scheduled_from is not None:
        stmt = stmt.where(Content.scheduled_at >= scheduled_from.replace(tzinfo=None))
    if scheduled_to is not None:
        stmt = stmt.where(Content.scheduled_at <= scheduled_to.replace(tzinfo=None))
    if favorites:
        stmt = stmt.where(Content.is_favorite.is_(True))
    return db.scalars(stmt.order_by(Content.updated_at.desc())).all()


@router.get("/stats")
def stats(profile_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Indicateurs du tableau de bord (F-36 à F-40)."""
    stmt = _owned_query(user)
    if profile_id is not None:
        stmt = stmt.where(Content.profile_id == profile_id)
    base = stmt.subquery()

    def group(col: str) -> dict:
        rows = db.execute(select(base.c[col], func.count()).group_by(base.c[col])).all()
        return {k: n for k, n in rows if k is not None}

    total = db.scalar(select(func.count()).select_from(base)) or 0
    edited = db.scalar(
        select(func.count(func.distinct(ContentVersion.content_id)))
        .where(ContentVersion.source == "utilisateur", ContentVersion.content_id.in_(select(base.c.id)))
    ) or 0
    logs = select(GenerationLog).where(GenerationLog.user_id == user.id, GenerationLog.kind == "generation")
    if profile_id is not None:
        logs = logs.where(GenerationLog.profile_id == profile_id)
    logs_sub = logs.subquery()
    since = datetime.combine(date.today(), time.min).replace(tzinfo=timezone.utc)
    return {
        "total": total,
        "by_status": group("status"),
        "by_platform": group("platform"),
        "by_type": group("type"),
        "by_engagement": group("engagement_pred"),
        "avg_quality": round(float(db.scalar(select(func.avg(base.c.quality_score))) or 0), 1) or None,
        "edit_rate": round(edited / total, 2) if total else 0,
        "generations": db.scalar(select(func.count()).select_from(logs_sub)) or 0,
        "generations_today": db.scalar(select(func.count()).select_from(logs_sub)
                                       .where(logs_sub.c.created_at >= since)) or 0,
        "daily_limit": get_settings().daily_generation_limit,
        "avg_latency_ms": int(db.scalar(select(func.avg(logs_sub.c.latency_ms))
                                        .where(logs_sub.c.success.is_(True))) or 0),
        "success_rate": _rate(db, logs_sub),
    }


def _rate(db: Session, logs_sub) -> float | None:
    total = db.scalar(select(func.count()).select_from(logs_sub)) or 0
    ok = db.scalar(select(func.count()).select_from(logs_sub).where(logs_sub.c.success.is_(True))) or 0
    return round(ok / total, 3) if total else None


@router.get("/export.csv")
def export_csv(profile_id: int | None = None, campaign_id: int | None = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Export du calendrier éditorial (F-29), ouvrable dans Excel."""
    stmt = _owned_query(user)
    if profile_id is not None:
        stmt = stmt.where(Content.profile_id == profile_id)
    if campaign_id is not None:
        stmt = stmt.where(Content.campaign_id == campaign_id)
    rows = db.scalars(stmt.order_by(Content.scheduled_at.is_(None), Content.scheduled_at)).all()
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Date", "Plateforme", "Type", "Statut", "Accroche", "Texte complet", "Score /10",
                     "Engagement prédit", "Visuel"])
    api = get_settings().public_api_url
    for c in rows:
        body = MarketingContent.model_validate(c.body)
        writer.writerow([
            c.scheduled_at.strftime("%Y-%m-%d %H:%M") if c.scheduled_at else "", c.platform, c.type, c.status,
            body.hook, body.full_text(), c.quality_score or "", c.engagement_pred or "",
            f"{api}{c.image_url}" if c.image_url else "",
        ])
    data = "﻿" + buf.getvalue()  # BOM : accents corrects dans Excel
    return StreamingResponse(iter([data]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="calendrier-marketgen.csv"'})


@router.get("/{content_id}", response_model=ContentOut)
def get_content(content_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned_content(db, user, content_id)


@router.patch("/{content_id}", response_model=ContentOut)
def update_content(content_id: int, data: ContentUpdate,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    content = _owned_content(db, user, content_id)
    changes = data.model_dump(exclude_unset=True)
    recompute = False
    if "body" in changes and changes["body"] is not None:
        body = _validate_body(changes.pop("body"))
        if body != content.body:
            content.body = body
            content.versions.append(ContentVersion(body=body, source="utilisateur"))
            recompute = True
    else:
        changes.pop("body", None)
    if "campaign_id" in changes:
        _check_campaign(db, changes["campaign_id"], content.profile_id)
    if changes.get("status") == "planifie" and not (changes.get("scheduled_at") or content.scheduled_at):
        raise HTTPException(status_code=422, detail="Une date de publication est requise pour planifier")
    if "scheduled_at" in changes:
        recompute = True
        if changes["scheduled_at"] is not None:
            changes["scheduled_at"] = changes["scheduled_at"].replace(tzinfo=None)
    for key, value in changes.items():
        setattr(content, key, value)
    if changes.get("scheduled_at") and content.status in ("brouillon", "pret") and "status" not in changes:
        content.status = "planifie"
    if changes.get("scheduled_at") is None and "scheduled_at" in changes and content.status == "planifie":
        content.status = "pret"
    if recompute:
        _refresh_engagement(content)
    db.commit()
    db.refresh(content)
    return content


@router.post("/{content_id}/evaluate", response_model=ContentOut)
def evaluate_content(content_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Relance le juge IA et la prédiction d'engagement sur la version actuelle."""
    content = _owned_content(db, user, content_id)
    bundle = build_context(db, user, profile_id=content.profile_id, content_type=content.type,
                           platform=content.platform, objective=content.objective,
                           language=content.language, product_id=content.product_id, use_rag=False)
    settings = get_settings()
    results, _ = evaluate(get_judge_providers() if settings.judge_enabled else None, bundle.ctx,
                          [MarketingContent.model_validate(content.body)])
    content.score_details = results[0]
    content.quality_score = results[0]["total"]
    _refresh_engagement(content)
    db.commit()
    db.refresh(content)
    return content


@router.post("/{content_id}/visual", response_model=ContentOut)
def regenerate_visual(content_id: int, provider: str | None = None,
                      user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    content = _owned_content(db, user, content_id)
    profile = db.get(BusinessProfile, content.profile_id)
    body = MarketingContent.model_validate(content.body)
    visual = make_visual(profile, image_prompt=body.image_prompt, headline=body.hook or body.text,
                         platform=content.platform, provider=provider)
    content.image_url = visual["path"]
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
