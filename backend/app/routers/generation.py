from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.ai.llm import LLMError, get_provider
from app.ai.vision import PhotoAnalysis, PhotoError, analyze_photo, save_photo
from app.models import BusinessProfile, Content, GenerationLog, User
from app.schemas import GenerateIn, GenerateOut, PhotoAnalysisOut, RegenerateIn, VisualIn, VisualOut
from app.services import build_context, check_quota, make_visual, owned_profile, run_generation

router = APIRouter(tags=["Génération IA"])


def _out(provider, log, variants, bundle) -> GenerateOut:
    ctx = bundle.ctx
    return GenerateOut(
        log_id=log.id, provider=provider.name, model=provider.model, platform=ctx.platform,
        content_type=ctx.content_type, language=ctx.language, variants=variants,
        rag_sources=bundle.rag_sources, preferences_used=len(ctx.preferred_examples),
    )


@router.post("/photos/analyze", response_model=PhotoAnalysisOut)
async def analyze_product_photo(profile_id: int = Form(...), file: UploadFile = File(...),
                                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """« Partir d'une photo » : enregistre la photo et la fait décrire par un modèle de vision."""
    profile = owned_profile(db, user, profile_id)
    check_quota(db, user)
    try:
        photo_url, jpeg = save_photo(await file.read())
    except PhotoError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    provider = get_provider()
    log = GenerationLog(user_id=user.id, profile_id=profile.id, provider=provider.name, model=provider.model,
                        request={"photo": photo_url}, prompt="analyse photo", kind="vision")
    try:
        analysis = analyze_photo(provider, jpeg, brand=profile.name, sector=profile.sector)
    except LLMError as exc:
        log.success, log.error = False, str(exc)
        db.add(log)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    log.response = analysis.model_dump_json()
    db.add(log)
    db.commit()
    return PhotoAnalysisOut(photo_url=photo_url, analysis=analysis.model_dump(), provider=provider.name)


@router.post("/generate", response_model=GenerateOut)
def generate_content(data: GenerateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    photo = None
    if data.photo is not None:
        try:
            photo = PhotoAnalysis.model_validate(data.photo).model_dump()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Analyse de photo invalide") from exc
    bundle = build_context(
        db, user, profile_id=data.profile_id, content_type=data.content_type, platform=data.platform,
        objective=data.objective, language=data.language, product_id=data.product_id,
        audience_id=data.audience_id, instructions=data.instructions, variants=data.variants,
        use_rag=data.use_rag, photo=photo,
    )
    provider, log, variants = run_generation(db, user, bundle, data.model_dump())
    return _out(provider, log, variants, bundle)


@router.post("/contents/{content_id}/regenerate", response_model=GenerateOut)
def regenerate_content(content_id: int, data: RegenerateIn,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Réécrit un contenu sauvegardé selon une consigne (« plus court », « plus drôle »…)."""
    content = db.get(Content, content_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Contenu introuvable")
    bundle = build_context(  # vérifie aussi la propriété du profil
        db, user, profile_id=content.profile_id, content_type=content.type, platform=content.platform,
        objective=content.objective, language=content.language, product_id=content.product_id,
        instructions=data.instruction, variants=2,
    )
    provider, log, variants = run_generation(
        db, user, bundle, {"regenerate": content_id, "instruction": data.instruction}, previous=content.body)
    return _out(provider, log, variants, bundle)


@router.post("/visuals", response_model=VisualOut)
def create_visual_route(data: VisualIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Génère un visuel pour une publication (avant ou après sauvegarde)."""
    profile: BusinessProfile = owned_profile(db, user, data.profile_id)
    return make_visual(profile, image_prompt=data.image_prompt, headline=data.headline,
                       platform=data.platform, provider=data.provider, base_image=data.base_image)
