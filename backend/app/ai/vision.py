"""Analyse d'une photo produit par un modèle de vision (« partir d'une photo »).

L'utilisateur importe une photo : le modèle décrit le produit (nom, matières, couleurs, style,
usages, public), ce qui alimente ensuite la génération des publications. La photo elle-même
peut servir de visuel de la publication (voir images.create_visual, paramètre base_path).
"""
import io
import json
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, ValidationError

from app.ai.generator import extract_json
from app.ai.llm import LLMError, LLMProvider
from app.config import get_settings

MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600
PHOTO_DIR = "photos"

VISION_SYSTEM = (
    "Tu es un expert en marketing produit et en photographie e-commerce. Tu décris précisément ce que "
    "tu VOIS sur la photo, sans inventer de prix, de marque, de garantie ni de caractéristique "
    "invisible. Tu réponds UNIQUEMENT en JSON valide, en français."
)

VISION_PROMPT = """Analyse cette photo de produit pour une marque {brand} ({sector}).
Réponds avec ce JSON :
{{
  "product_name": "nom court et descriptif du produit (3 à 6 mots)",
  "description": "description factuelle en 1 à 2 phrases",
  "features": ["3 à 6 caractéristiques visibles : matière, forme, motif, finition…"],
  "colors": ["2 à 4 couleurs dominantes, en mots"],
  "style": "style ou ambiance (ex. artisanal, minimaliste, luxe, bohème)",
  "use_cases": ["2 ou 3 usages ou contextes d'utilisation"],
  "audience": "public probable en une phrase",
  "photo_quality": "bonne | moyenne | faible",
  "photo_tip": "un conseil pour améliorer la photo (lumière, cadrage, fond), ou chaîne vide",
  "image_prompt": "description en anglais d'une mise en scène lifestyle de ce produit"
}}"""


class PhotoAnalysis(BaseModel):
    product_name: str = Field(min_length=1, max_length=120)
    description: str = ""
    features: list[str] = Field(default_factory=list)
    colors: list[str] = Field(default_factory=list)
    style: str = ""
    use_cases: list[str] = Field(default_factory=list)
    audience: str = ""
    photo_quality: str = "moyenne"
    photo_tip: str = ""
    image_prompt: str = ""


class PhotoError(Exception):
    pass


def save_photo(data: bytes) -> tuple[str, bytes]:
    """Valide, oriente, redimensionne et enregistre la photo. Renvoie (chemin /media/…, JPEG)."""
    if len(data) > MAX_BYTES:
        raise PhotoError("Photo trop volumineuse (8 Mo maximum)")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise PhotoError("Fichier image invalide (JPEG, PNG ou WebP attendu)") from exc
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88, optimize=True)
    out_dir = Path(get_settings().media_dir) / PHOTO_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.jpg"
    (out_dir / name).write_bytes(buf.getvalue())
    return f"/media/{PHOTO_DIR}/{name}", buf.getvalue()


def resolve_photo(media_path: str) -> Path:
    """Chemin disque d'une photo importée ; refuse tout chemin hors du dossier des photos."""
    root = (Path(get_settings().media_dir) / PHOTO_DIR).resolve()
    if not media_path.startswith(f"/media/{PHOTO_DIR}/"):
        raise PhotoError("Photo inconnue")
    path = (root / media_path.rsplit("/", 1)[-1]).resolve()
    if path.parent != root or not path.exists():
        raise PhotoError("Photo introuvable")
    return path


def _color_name(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    if mx < 60:
        return "noir"
    if mn > 200:
        return "blanc"
    if mx - mn < 25:
        return "gris"
    if r >= g and r >= b:
        return "beige" if g > 150 and b > 110 else ("orange" if g > 100 else "rouge")
    if g >= r and g >= b:
        return "vert"
    return "violet" if r > 120 else "bleu"


def mock_analysis(jpeg: bytes, brand: str) -> str:
    """Analyse simulée (mode démo) : couleurs dominantes réelles, reste générique."""
    img = Image.open(io.BytesIO(jpeg)).convert("RGB").resize((64, 64))
    palette = img.quantize(colors=4).convert("RGB").getcolors(4096) or []
    colors = list(dict.fromkeys(_color_name(c) for _, c in sorted(palette, reverse=True)))[:3]
    return json.dumps({
        "product_name": f"Produit {brand}",
        "description": "Produit photographié (analyse simulée : activez un fournisseur LLM pour une vraie description).",
        "features": ["fabrication soignée", "design original"],
        "colors": colors,
        "style": "artisanal",
        "use_cases": ["décoration", "cadeau"],
        "audience": "Clients sensibles à la qualité et à l'artisanat",
        "photo_quality": "moyenne",
        "photo_tip": "Photographiez en lumière naturelle, sur un fond neutre.",
        "image_prompt": "Lifestyle product photo in a bright moroccan interior, natural light",
    }, ensure_ascii=False)


def analyze_photo(provider: LLMProvider, jpeg: bytes, *, brand: str, sector: str) -> PhotoAnalysis:
    prompt = VISION_PROMPT.format(brand=brand, sector=sector or "commerce")
    raw = provider.complete_json_vision(VISION_SYSTEM, prompt, jpeg, "image/jpeg",
                                        mock=lambda: mock_analysis(jpeg, brand))
    try:
        return PhotoAnalysis.model_validate(extract_json(raw))
    except (json.JSONDecodeError, ValidationError, AttributeError) as exc:
        raise LLMError(f"Analyse de la photo illisible : {str(exc)[:200]}") from exc
