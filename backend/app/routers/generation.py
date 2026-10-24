from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.generator import GenerationResult, generate
from app.ai.llm import LLMError, get_provider
from app.ai.prompts import GenerationContext
from app.database import get_db
from app.deps import get_current_user
from app.models import Audience, BusinessProfile, Content, GenerationLog, Product, User
from app.schemas import GeneratedVariant, GenerateIn, GenerateOut, RegenerateIn

router = APIRouter(tags=["Génération IA"])


def _context_from_request(db: Session, user: User, data: GenerateIn) -> GenerationContext:
    profile = db.get(BusinessProfile, data.profile_id)
    if profile is None or profile.user_id != user.id:
        raise HTTPException(status_code=404, detail="Profil introuvable")

    product = None
    if data.product_id is not None:
        p = db.get(Product, data.product_id)
        if p is None or p.profile_id != profile.id:
            raise HTTPException(status_code=404, detail="Produit introuvable")
        product = {"name": p.name, "description": p.description, "price": p.price,
                   "currency": p.currency, "features": p.features}

    audience_obj = None
    if data.audience_id is not None:
        audience_obj = db.get(Audience, data.audience_id)
        if audience_obj is None or audience_obj.profile_id != profile.id:
            raise HTTPException(status_code=404, detail="Public cible introuvable")
    elif profile.audiences:
        audience_obj = profile.audiences[0]
    audience = None
    if audience_obj is not None:
        audience = {"age_range": audience_obj.age_range, "interests": audience_obj.interests,
                    "region": audience_obj.region}

    return GenerationContext(
        brand_name=profile.name, sector=profile.sector, description=profile.description,
        values=profile.values, location=profile.location, tone=profile.tone,
        platform=data.platform, content_type=data.content_type, objective=data.objective,
        language=data.language, variants=data.variants, product=product, audience=audience,
        instructions=data.instructions,
    )


def _run(db: Session, user: User, ctx: GenerationContext, request: dict, profile_id: int):
    provider = get_provider()
    log = GenerationLog(user_id=user.id, profile_id=profile_id, provider=provider.name,
                        model=provider.model, request=request, prompt="")
    try:
        result: GenerationResult = generate(provider, ctx)
    except LLMError as exc:
        log.success, log.error = False, str(exc)
        db.add(log)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    log.prompt, log.response, log.latency_ms = result.prompt, result.raw_response, result.latency_ms
    db.add(log)
    db.commit()
    return provider, log, result


def _to_out(provider, log, result, ctx: GenerationContext) -> GenerateOut:
    return GenerateOut(
        log_id=log.id, provider=provider.name, model=provider.model, platform=ctx.platform,
        content_type=ctx.content_type, language=ctx.language,
        variants=[
            GeneratedVariant(index=i, body=v.content.model_dump(), char_count=len(v.content.full_text()),
                             warnings=v.warnings)
            for i, v in enumerate(result.variants)
        ],
    )


@router.post("/generate", response_model=GenerateOut)
def generate_content(
    data: GenerateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    ctx = _context_from_request(db, user, data)
    provider, log, result = _run(db, user, ctx, data.model_dump(), data.profile_id)
    return _to_out(provider, log, result, ctx)


@router.post("/contents/{content_id}/regenerate", response_model=GenerateOut)
def regenerate_content(
    content_id: int, data: RegenerateIn,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Réécrit un contenu sauvegardé selon une consigne (« plus court », « plus drôle »…)."""
    content = db.get(Content, content_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Contenu introuvable")
    request = GenerateIn(
        profile_id=content.profile_id, content_type=content.type, platform=content.platform,
        objective=content.objective, language=content.language, product_id=content.product_id,
        instructions=data.instruction, variants=2,
    )
    ctx = _context_from_request(db, user, request)  # vérifie aussi la propriété du profil
    ctx.previous = content.body
    provider, log, result = _run(db, user, ctx, {"regenerate": content_id, **request.model_dump()},
                                 content.profile_id)
    return _to_out(provider, log, result, ctx)
