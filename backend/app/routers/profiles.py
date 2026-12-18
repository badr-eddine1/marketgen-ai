import io
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.preferences import MIN_SIGNALS, learn as learn_preferences
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, get_owned_profile
from app.models import Audience, BusinessProfile, Product, User
from app.schemas import (
    AudienceIn,
    AudienceOut,
    ProductIn,
    ProductOut,
    ProfileIn,
    ProfileOut,
    ProfileUpdate,
)

router = APIRouter(prefix="/profiles", tags=["Profils d'entreprise"])


@router.get("", response_model=list[ProfileOut])
def list_profiles(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(BusinessProfile).where(BusinessProfile.user_id == user.id).order_by(BusinessProfile.id)
    ).all()


@router.post("", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def create_profile(
    data: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    profile = BusinessProfile(user_id=user.id, **data.model_dump())
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/{profile_id}", response_model=ProfileOut)
def get_profile(profile: BusinessProfile = Depends(get_owned_profile)):
    return profile


@router.patch("/{profile_id}", response_model=ProfileOut)
def update_profile(
    data: ProfileUpdate,
    profile: BusinessProfile = Depends(get_owned_profile),
    db: Session = Depends(get_db),
):
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    db.delete(profile)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{profile_id}/logo", response_model=ProfileOut)
async def upload_logo(file: UploadFile = File(...), profile: BusinessProfile = Depends(get_owned_profile),
                      db: Session = Depends(get_db)):
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Logo trop volumineux (5 Mo maximum)")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=422, detail="Fichier image invalide") from exc
    img.thumbnail((800, 800))
    out_dir = Path(get_settings().media_dir) / "logos"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.png"
    img.convert("RGBA").save(out_dir / name, "PNG")
    profile.logo_url = f"/media/logos/{name}"
    db.commit()
    db.refresh(profile)
    return profile


# ---------- Produits ----------
def _owned_product(profile: BusinessProfile, product_id: int, db: Session) -> Product:
    product = db.get(Product, product_id)
    if product is None or product.profile_id != profile.id:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    return product


@router.post("/{profile_id}/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def add_product(
    data: ProductIn, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)
):
    product = Product(profile_id=profile.id, **data.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.put("/{profile_id}/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    data: ProductIn,
    profile: BusinessProfile = Depends(get_owned_profile),
    db: Session = Depends(get_db),
):
    product = _owned_product(profile, product_id, db)
    for key, value in data.model_dump().items():
        setattr(product, key, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{profile_id}/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: int, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)
):
    db.delete(_owned_product(profile, product_id, db))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Public cible ----------
@router.post("/{profile_id}/audiences", response_model=AudienceOut, status_code=status.HTTP_201_CREATED)
def add_audience(
    data: AudienceIn, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)
):
    audience = Audience(profile_id=profile.id, **data.model_dump())
    db.add(audience)
    db.commit()
    db.refresh(audience)
    return audience


@router.delete("/{profile_id}/audiences/{audience_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_audience(
    audience_id: int, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)
):
    audience = db.get(Audience, audience_id)
    if audience is None or audience.profile_id != profile.id:
        raise HTTPException(status_code=404, detail="Public cible introuvable")
    db.delete(audience)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{profile_id}/preferences")
def learned_preferences(profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    """Ce que l'IA a appris des retouches et des choix de l'utilisateur pour ce profil (IA-6)."""
    prefs = learn_preferences(db, profile.id)
    return {"n_edits": prefs.n_edits, "n_choices": prefs.n_choices, "min_signals": MIN_SIGNALS,
            "rules": prefs.rules}
