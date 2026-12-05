"""Campagnes et agent planificateur (IA-8)."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.agent import CampaignPlan, make_plan
from app.ai.llm import LLMError, get_provider
from app.database import get_db
from app.deps import get_current_user
from app.models import BusinessProfile, Campaign, Content, GenerationLog, Product, User
from app.schemas import CampaignIn, CampaignOut, CampaignUpdate, PlanApply, PlanRequest
from app.services import check_quota, execute_plan, owned_profile

router = APIRouter(prefix="/campaigns", tags=["Campagnes et agent IA"])


def _stats(db: Session, campaign_id: int) -> dict:
    rows = db.execute(select(Content.status, func.count()).where(Content.campaign_id == campaign_id)
                      .group_by(Content.status)).all()
    by_status = {k: n for k, n in rows}
    total = sum(by_status.values())
    done = by_status.get("planifie", 0) + by_status.get("publie", 0)
    avg = db.scalar(select(func.avg(Content.quality_score)).where(Content.campaign_id == campaign_id))
    return {"total": total, "by_status": by_status, "progress": round(done / total, 2) if total else 0,
            "avg_quality": round(float(avg), 1) if avg else None}


def _out(db: Session, c: Campaign) -> CampaignOut:
    out = CampaignOut.model_validate(c)
    out.stats = _stats(db, c.id)
    return out


def _owned(db: Session, user: User, campaign_id: int) -> Campaign:
    c = db.get(Campaign, campaign_id)
    if c is None or db.get(BusinessProfile, c.profile_id).user_id != user.id:
        raise HTTPException(status_code=404, detail="Campagne introuvable")
    return c


def _dt(d: date | None) -> datetime | None:
    return datetime.combine(d, time.min) if d else None


@router.get("", response_model=list[CampaignOut])
def list_campaigns(profile_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_profile(db, user, profile_id)
    rows = db.scalars(select(Campaign).where(Campaign.profile_id == profile_id)
                      .order_by(Campaign.created_at.desc())).all()
    return [_out(db, c) for c in rows]


@router.post("", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(data: CampaignIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_profile(db, user, data.profile_id)
    c = Campaign(profile_id=data.profile_id, name=data.name, objective=data.objective,
                 description=data.description, start_date=_dt(data.start_date), end_date=_dt(data.end_date))
    db.add(c)
    db.commit()
    db.refresh(c)
    return _out(db, c)


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(db, _owned(db, user, campaign_id))


@router.patch("/{campaign_id}", response_model=CampaignOut)
def update_campaign(campaign_id: int, data: CampaignUpdate,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, user, campaign_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(c, key, _dt(value) if key in ("start_date", "end_date") else value)
    db.commit()
    db.refresh(c)
    return _out(db, c)


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campaign(campaign_id: int, delete_contents: bool = False,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, user, campaign_id)
    for content in list(c.contents):
        if delete_contents:
            db.delete(content)
        else:
            content.campaign_id = None
    db.delete(c)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Agent ----------
def _products(db: Session, profile: BusinessProfile, product_id: int | None) -> list[dict]:
    products = profile.products
    if product_id is not None:
        p = db.get(Product, product_id)
        if p is None or p.profile_id != profile.id:
            raise HTTPException(status_code=404, detail="Produit introuvable")
        products = [p]
    return [{"name": p.name, "price": p.price, "description": p.description} for p in products[:6]]


@router.post("/agent/plan")
def plan_campaign(data: PlanRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Étape 1 : l'agent propose un plan, que l'utilisateur relit et modifie avant exécution."""
    profile = owned_profile(db, user, data.profile_id)
    check_quota(db, user)
    start = data.start_date or (date.today() + timedelta(days=1))
    provider = get_provider()
    log = GenerationLog(user_id=user.id, profile_id=profile.id, provider=provider.name, model=provider.model,
                        request=data.model_dump(mode="json"), prompt="", kind="plan")
    try:
        plan, prompt = make_plan(
            provider,
            brand={"name": profile.name, "sector": profile.sector, "description": profile.description,
                   "tone": profile.tone, "location": profile.location},
            goal=data.goal, start=start, days=data.duration_days, platforms=data.platforms,
            posts_per_week=data.posts_per_week, language=data.language,
            products=_products(db, profile, data.product_id),
        )
    except LLMError as exc:
        log.success, log.error = False, str(exc)
        db.add(log)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    log.prompt, log.response = prompt, plan.model_dump_json()
    db.add(log)
    db.commit()
    return {"start_date": start.isoformat(), "plan": plan.model_dump()}


@router.post("/agent/apply", response_model=dict)
def apply_plan(data: PlanApply, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Étape 2 : l'agent exécute le plan validé (génération, évaluation, visuels, planification)."""
    profile = owned_profile(db, user, data.profile_id)
    try:
        plan = CampaignPlan.model_validate(data.plan)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"Plan invalide : {exc.error_count()} erreur(s)") from exc
    if data.product_id is not None:
        _products(db, profile, data.product_id)
    start = data.start_date or (date.today() + timedelta(days=1))
    campaign, steps = execute_plan(db, user, profile, plan, start=start, language=data.language,
                                   goal=data.goal, product_id=data.product_id, with_visuals=data.with_visuals)
    return {"campaign": _out(db, campaign).model_dump(mode="json"), "steps": steps}
