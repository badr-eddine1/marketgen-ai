"""Orchestration des briques IA, utilisée par les routes de l'API.

Contexte (profil + produit + cible + RAG + préférences) → génération → garde-fous → juge →
prédiction d'engagement → journalisation.
"""
import time as timer
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai import agent as agent_mod
from app.ai.generator import generate
from app.ai.images import create_visual
from app.ai.judge import evaluate
from app.ai.llm import LLMError, LLMProvider, get_judge_providers, get_provider
from app.ai.platforms import PLATFORMS, MarketingContent, check_constraints
from app.ai.preferences import learn as learn_preferences
from app.ai.prompts import GenerationContext
from app.ai.rag import retrieve
from app.ai.refine import needs_refine, refine
from app.ai.safety import check_content
from app.ai.vision import PhotoError, resolve_photo
from app.config import get_settings
from app.ml import engagement
from app.models import (
    Audience, BusinessProfile, Campaign, Content, ContentVersion, GenerationLog, Product, User,
)

BEST_HOURS = [8, 12, 13, 17, 18, 19, 20, 21, 22]


# ---------- Quotas ----------
def check_quota(db: Session, user: User) -> None:
    limit = get_settings().daily_generation_limit
    since = datetime.combine(date.today(), time.min).replace(tzinfo=timezone.utc)
    used = db.scalar(select(func.count()).select_from(GenerationLog).where(
        GenerationLog.user_id == user.id, GenerationLog.created_at >= since,
        GenerationLog.kind == "generation")) or 0
    if used >= limit:
        raise HTTPException(status_code=429, detail=f"Limite quotidienne de {limit} générations atteinte.")


# ---------- Contexte ----------
@dataclass
class ContextBundle:
    ctx: GenerationContext
    profile: BusinessProfile
    product: Product | None
    rag_sources: list[dict]


def owned_profile(db: Session, user: User, profile_id: int) -> BusinessProfile:
    profile = db.get(BusinessProfile, profile_id)
    if profile is None or profile.user_id != user.id:
        raise HTTPException(status_code=404, detail="Profil introuvable")
    return profile


def preferred_examples(db: Session, profile_id: int, platform: str, limit: int = 3,
                       content_type: str | None = None) -> list[str]:
    """Contenus que l'utilisateur a validés, corrigés ou mis en favori (IA-6), même plateforme d'abord.

    Seuls les contenus du même type servent d'exemples : un post de 600 caractères ne doit pas
    servir de modèle à un slogan de 8 mots."""
    edited = select(ContentVersion.content_id).where(ContentVersion.source == "utilisateur")
    rows = db.scalars(
        select(Content).where(
            Content.profile_id == profile_id,
            *([Content.type == content_type] if content_type else []),
            or_(Content.id.in_(edited), Content.is_favorite.is_(True),
                Content.status.in_(["pret", "planifie", "publie"])),
        ).order_by((Content.platform == platform).desc(), Content.updated_at.desc()).limit(limit)
    ).all()
    return [MarketingContent.model_validate(c.body).full_text() for c in rows]


def build_context(db: Session, user: User, *, profile_id: int, content_type: str, platform: str,
                  objective: str, language: str, product_id: int | None = None,
                  audience_id: int | None = None, instructions: str = "", variants: int = 3,
                  use_rag: bool = True, photo: dict | None = None) -> ContextBundle:
    profile = owned_profile(db, user, profile_id)
    product = None
    product_dict = None
    if product_id is not None:
        product = db.get(Product, product_id)
        if product is None or product.profile_id != profile.id:
            raise HTTPException(status_code=404, detail="Produit introuvable")
        product_dict = {"name": product.name, "description": product.description, "price": product.price,
                        "currency": product.currency, "features": product.features}

    audience_obj = None
    if audience_id is not None:
        audience_obj = db.get(Audience, audience_id)
        if audience_obj is None or audience_obj.profile_id != profile.id:
            raise HTTPException(status_code=404, detail="Public cible introuvable")
    elif profile.audiences:
        audience_obj = profile.audiences[0]
    audience = None
    if audience_obj is not None:
        audience = {"age_range": audience_obj.age_range, "interests": audience_obj.interests,
                    "region": audience_obj.region}

    rag_sources: list[dict] = []
    brand_examples: list[str] = []
    if use_rag:
        query = " ".join(filter(None, [
            product.name if product else "", product.description if product else "",
            " ".join(product.features) if product else "", instructions, profile.sector, objective,
            (photo or {}).get("product_name", ""), " ".join((photo or {}).get("features") or []),
        ]))
        hits = retrieve(db, profile.id, query or profile.description or profile.name)
        brand_examples = [h.text for h in hits]
        rag_sources = [{"document_id": h.document_id, "score": h.score, "excerpt": h.text[:180]} for h in hits]

    ctx = GenerationContext(
        brand_name=profile.name, sector=profile.sector, description=profile.description,
        values=profile.values, location=profile.location, tone=profile.tone, platform=platform,
        content_type=content_type, objective=objective, language=language, variants=variants,
        product=product_dict, audience=audience, instructions=instructions,
        brand_examples=brand_examples,
        preferred_examples=preferred_examples(db, profile.id, platform, content_type=content_type),
        learned_preferences=learn_preferences(db, profile.id).rules,
        photo=photo,
    )
    return ContextBundle(ctx, profile, product, rag_sources)


# ---------- Engagement ----------
def predict_engagement(body: dict, platform: str, when: datetime | None = None,
                       suggest_slot: bool = True, content_type: str = "post") -> dict | None:
    content = MarketingContent.model_validate(body)
    is_video = content_type == "script"  # un script décrit une vidéo courte
    text = content.full_text()
    hour, weekday = (when.hour, when.weekday()) if when else (19, 2)
    result = engagement.predict(text, platform, hour, weekday, content.hook, is_video=is_video)
    if result is None:
        return None
    result["hour"], result["weekday"] = hour, weekday
    if suggest_slot:
        best = None
        for wd in (1, 3, 5, 6):  # mardi, jeudi, samedi, dimanche
            for h in BEST_HOURS:
                p = engagement.predict(text, platform, h, wd, content.hook, is_video=is_video)
                score = p["probabilities"].get("eleve", 0)
                if best is None or score > best["proba_eleve"]:
                    best = {"hour": h, "weekday": wd, "proba_eleve": score}
        result["best_slot"] = best
    return result


# ---------- Génération complète ----------
def _context_text(bundle: ContextBundle) -> str:
    c = bundle.ctx
    parts = [c.instructions, c.description, c.values, " ".join(c.brand_examples)]
    if c.photo:
        parts += [c.photo.get("description", ""), " ".join(c.photo.get("features") or [])]
    if c.product:
        parts += [c.product.get("description") or "", " ".join(c.product.get("features") or [])]
    return " ".join(p for p in parts if p)


def run_generation(db: Session, user: User, bundle: ContextBundle, request: dict,
                   previous: dict | None = None) -> tuple[LLMProvider, GenerationLog, list[dict]]:
    check_quota(db, user)
    settings = get_settings()
    provider = get_provider()
    ctx = bundle.ctx
    ctx.previous = previous
    log = GenerationLog(user_id=user.id, profile_id=bundle.profile.id, provider=provider.name,
                        model=provider.model, request=request, prompt="", kind="generation")
    try:
        result = generate(provider, ctx)
    except LLMError as exc:
        log.success, log.error = False, str(exc)
        db.add(log)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    contents = [v.content for v in result.variants]
    warnings = [v.warnings for v in result.variants]
    judges = get_judge_providers() if settings.judge_enabled else None
    evaluations, _ = evaluate(judges, ctx, contents)
    if judges and settings.refine_enabled:
        _refine_weak_variants(provider, judges, ctx, contents, warnings, evaluations)
    price = bundle.product.price if bundle.product else None
    context_text = _context_text(bundle)

    variants = []
    for i, (content, ev) in enumerate(zip(contents, evaluations)):
        body = content.model_dump()
        safety = check_content(content.full_text(), product_price=price, context_text=context_text)
        variants.append({
            "index": i,
            "body": body,
            "char_count": len(content.full_text()),
            "warnings": warnings[i],
            "safety": safety,
            "score": ev,
            "engagement": predict_engagement(body, ctx.platform, content_type=ctx.content_type),
        })
    variants.sort(key=lambda x: -x["score"]["total"])

    log.prompt, log.response, log.latency_ms = result.prompt, result.raw_response, result.latency_ms
    log.evaluations = [{"index": v["index"], "score": v["score"], "engagement": v["engagement"],
                        "safety": v["safety"]} for v in variants]
    db.add(log)
    db.commit()
    return provider, log, variants


def _refine_weak_variants(provider: LLMProvider, judges: list[LLMProvider], ctx, contents: list,
                          warnings: list, evaluations: list[dict]) -> None:
    """Autocorrection : réécrit les variantes les plus faibles, garde la version si elle progresse."""
    settings = get_settings()
    weak = sorted((i for i, ev in enumerate(evaluations) if needs_refine(ev, settings.refine_threshold)),
                  key=lambda i: evaluations[i]["total"])[: settings.refine_max_variants]
    for i in weak:
        before = evaluations[i]
        new = refine(provider, ctx, contents[i], before, settings.refine_threshold)
        if new is None:
            continue
        (after,), _ = evaluate(judges, ctx, [new])
        if after["total"] > before["total"]:
            _, new_warnings = check_constraints(new, ctx.platform, ctx.content_type)
            contents[i], warnings[i] = new, new_warnings
            evaluations[i] = {**after, "refined": {"before": before["total"], "after": after["total"]}}


# ---------- Visuels ----------
def make_visual(profile: BusinessProfile, *, image_prompt: str, headline: str, platform: str,
                provider: str | None = None, base_image: str | None = None) -> dict:
    settings = get_settings()
    base_path = None
    if base_image:
        try:
            base_path = resolve_photo(base_image)
        except PhotoError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    logo_path = None
    if profile.logo_url.startswith("/media/"):
        logo_path = Path(settings.media_dir) / profile.logo_url.removeprefix("/media/")
    return create_visual(prompt=image_prompt or f"{profile.sector} {profile.name}", headline=headline,
                         ratio=PLATFORMS[platform].image_ratio, brand=profile.name,
                         colors=profile.colors, logo_path=logo_path, provider=provider, base_path=base_path)


# ---------- Agent de campagne ----------
def execute_plan(db: Session, user: User, profile: BusinessProfile, plan: agent_mod.CampaignPlan, *,
                 start: date, language: str, goal: str, product_id: int | None,
                 with_visuals: bool) -> tuple[Campaign, list[dict]]:
    check_quota(db, user)
    trace = agent_mod.Trace()
    campaign = Campaign(
        profile_id=profile.id, name=plan.name, description=plan.summary or goal, status="active",
        objective=plan.items[0].objective if plan.items else "notoriete",
        start_date=datetime.combine(start, time.min),
        end_date=datetime.combine(start, time.min) + (timedelta(days=max(i.day_offset for i in plan.items))),
        plan={"goal": goal, "summary": plan.summary, "items": [i.model_dump() for i in plan.items]},
    )
    db.add(campaign)
    db.commit()
    trace.log("create_campaign", f"Campagne « {plan.name} » créée ({len(plan.items)} publications prévues)")

    for n, item in enumerate(plan.items, start=1):
        label = f"[{n}/{len(plan.items)}] {item.platform} · {item.theme}"
        t0 = timer.perf_counter()
        try:
            bundle = build_context(
                db, user, profile_id=profile.id, content_type=item.content_type, platform=item.platform,
                objective=item.objective, language=language, product_id=product_id,
                instructions=f"Campagne « {plan.name} ». Thème : {item.theme}. Angle : {item.angle}",
                variants=2,
            )
            trace.log("retrieve_brand_context", f"{label} — {len(bundle.rag_sources)} extrait(s) de marque", True, t0)
            t1 = timer.perf_counter()
            _, log, variants = run_generation(db, user, bundle, {"agent_item": item.model_dump(), "campaign": campaign.id})
            best = variants[0]
            trace.log("generate_post", f"{label} — 2 variantes, meilleure notée {best['score']['total']}/10", True, t1)

            when = agent_mod.schedule_datetime(start, item)
            eng = predict_engagement(best["body"], item.platform, when, suggest_slot=False, content_type=item.content_type)
            content = Content(
                profile_id=profile.id, campaign_id=campaign.id, product_id=product_id, type=item.content_type,
                platform=item.platform, language=language, objective=item.objective, body=best["body"],
                status="planifie", scheduled_at=when, quality_score=best["score"]["total"],
                score_details=best["score"], engagement_pred=eng["label"] if eng else None,
                engagement_details=eng,
            )
            content.versions.append(ContentVersion(body=best["body"], source="ia"))
            log.selected_variant = best["index"]
            if with_visuals:
                t2 = timer.perf_counter()
                visual = make_visual(profile, image_prompt=best["body"].get("image_prompt", ""),
                                     headline=best["body"].get("hook") or best["body"]["text"],
                                     platform=item.platform)
                content.image_url = visual["path"]
                trace.log("create_visual", f"{label} — visuel {visual['provider']}", True, t2)
            db.add(content)
            db.commit()
            trace.log("schedule_post", f"{label} — planifié le {when:%d/%m à %H:%M}"
                      + (f", engagement prédit : {eng['label_fr']}" if eng else ""))
        except HTTPException as exc:
            db.rollback()
            trace.log("generate_post", f"{label} — échec : {exc.detail}", False, t0)
            if exc.status_code == 429:
                break
    db.refresh(campaign)
    return campaign, trace.steps
