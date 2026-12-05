"""Création de visuels (IA-9).

1. Le LLM a déjà rédigé un `image_prompt` (en anglais) pour chaque publication.
2. Une image est générée au format de la plateforme par le fournisseur choisi (IMAGE_PROVIDER) :
   - template     : visuel graphique généré localement aux couleurs de la marque (sans clé, hors ligne)
   - pollinations : modèle de diffusion gratuit en ligne (sans clé)
   - openai       : gpt-image-1
   - gemini       : gemini-2.5-flash-image
   En cas d'échec du fournisseur, on bascule sur `template` et on le signale.
3. Composition avec Pillow : accroche de la publication, nom de la marque et logo.
   L'arabe est mis en forme correctement (liaison des lettres et sens de lecture).
"""
import base64
import io
import math
import random
import re
import uuid
from pathlib import Path
from urllib.parse import quote

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from app.config import Settings, get_settings

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
SIZES = {"1:1": (1080, 1080), "4:5": (1080, 1350), "9:16": (1080, 1920)}
DEFAULT_COLORS = ["#4a3fd0", "#1b1846", "#f0ae2e"]
_ARABIC = re.compile(r"[؀-ۿ]")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]")
HAS_RAQM = features.check("raqm")


class ImageError(Exception):
    pass


# ---------- Texte (latin + arabe) ----------
def _font(size: int, weight: str = "Bold", arabic: bool = False) -> ImageFont.FreeTypeFont:
    path = FONTS / ("NotoSansArabic.ttf" if arabic else "Inter.ttf")
    try:
        font = ImageFont.truetype(str(path), size,
                                  layout_engine=ImageFont.Layout.RAQM if HAS_RAQM else ImageFont.Layout.BASIC)
        font.set_variation_by_name(weight)
        return font
    except (OSError, ValueError):
        return ImageFont.load_default(size)


def _shape(text: str) -> str:
    """Sans libraqm (cas fréquent sous Windows), on met en forme l'arabe nous-mêmes."""
    if HAS_RAQM or not _ARABIC.search(text):
        return text
    import arabic_reshaper
    from bidi.algorithm import get_display

    return get_display(arabic_reshaper.reshape(text))


def clean_overlay(text: str, max_chars: int = 110) -> str:
    text = _EMOJI.sub("", text).replace("\n", " ")
    text = re.sub(r"#\w+", "", text)
    text = re.sub(r"\s+", " ", text).strip(" -–—:")
    if len(text) > max_chars:
        text = text[: max_chars].rsplit(" ", 1)[0] + "…"
    return text


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(_shape(trial), font=font) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _draw_text(draw, xy, text, font, fill, anchor="la", rtl=False):
    kwargs = {"direction": "rtl"} if (rtl and HAS_RAQM) else {}
    draw.text(xy, _shape(text), font=font, fill=fill, anchor=anchor, **kwargs)


# ---------- Couleurs ----------
def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return _rgb(DEFAULT_COLORS[0])


def _luminance(rgb) -> float:
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _mix(a, b, t: float):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------- Fonds ----------
def template_background(size: tuple[int, int], colors: list[str], seed: str) -> Image.Image:
    """Fond graphique aux couleurs de la marque : dégradé diagonal et formes douces."""
    w, h = size
    palette = [_rgb(c) for c in (colors or DEFAULT_COLORS)] + [_rgb(c) for c in DEFAULT_COLORS]
    c1, c2 = palette[0], palette[1]
    rng = random.Random(seed)
    small = Image.new("RGB", (w // 8, h // 8))
    px = small.load()
    for y in range(small.height):
        for x in range(small.width):
            t = (x / small.width * 0.45 + y / small.height * 0.55)
            px[x, y] = _mix(c1, c2, t)
    img = small.resize(size, Image.BICUBIC)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    accent = palette[2] if len(palette) > 2 else (255, 255, 255)
    for _ in range(5):
        r = rng.randint(w // 6, w // 2)
        cx, cy = rng.randint(-r // 2, w), rng.randint(-r // 2, int(h * 0.7))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*accent, rng.randint(18, 45)))
    for i in range(3):  # arcs fins, motif discret
        r = int(w * (0.35 + 0.15 * i))
        d.arc((w - r, -r // 3, w + r, r * 2 - r // 3), 90, 200, fill=(255, 255, 255, 60), width=3)
    layer = layer.filter(ImageFilter.GaussianBlur(2))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def _cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Redimensionne et recadre au centre pour remplir exactement `size`."""
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    img = img.resize((math.ceil(img.width * scale), math.ceil(img.height * scale)), Image.LANCZOS)
    left, top = (img.width - tw) // 2, (img.height - th) // 2
    return img.crop((left, top, left + tw, top + th)).convert("RGB")


# ---------- Fournisseurs ----------
def _openai_image(prompt: str, ratio: str, settings: Settings) -> Image.Image:
    if not settings.openai_api_key:
        raise ImageError("OPENAI_API_KEY manquante")
    size = "1024x1024" if ratio == "1:1" else "1024x1536"
    resp = httpx.post("https://api.openai.com/v1/images/generations",
                      headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                      json={"model": "gpt-image-1", "prompt": prompt, "size": size, "n": 1}, timeout=180)
    if resp.status_code >= 400:
        raise ImageError(f"OpenAI images : {resp.status_code} {resp.text[:200]}")
    return Image.open(io.BytesIO(base64.b64decode(resp.json()["data"][0]["b64_json"])))


def _gemini_image(prompt: str, ratio: str, settings: Settings) -> Image.Image:
    if not settings.gemini_api_key:
        raise ImageError("GEMINI_API_KEY manquante")
    resp = httpx.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent",
        headers={"x-goog-api-key": settings.gemini_api_key},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}},
        timeout=180,
    )
    if resp.status_code >= 400:
        raise ImageError(f"Gemini images : {resp.status_code} {resp.text[:200]}")
    for part in resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", []):
        data = part.get("inlineData") or part.get("inline_data")
        if data:
            return Image.open(io.BytesIO(base64.b64decode(data["data"])))
    raise ImageError("Gemini n'a renvoyé aucune image")


def _pollinations_image(prompt: str, ratio: str, settings: Settings) -> Image.Image:
    w, h = SIZES[ratio]
    url = (f"https://image.pollinations.ai/prompt/{quote(prompt[:900])}"
           f"?width={w}&height={h}&nologo=true&seed={random.randint(1, 10**6)}")
    try:
        resp = httpx.get(url, timeout=120, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise ImageError(f"Pollinations injoignable : {exc}") from exc
    if resp.status_code >= 400 or not resp.headers.get("content-type", "").startswith("image"):
        raise ImageError(f"Pollinations : réponse {resp.status_code}")
    return Image.open(io.BytesIO(resp.content))


PROVIDERS = {"openai": _openai_image, "gemini": _gemini_image, "pollinations": _pollinations_image}


# ---------- Composition ----------
def compose(base: Image.Image, *, headline: str, brand: str, colors: list[str],
            logo: Image.Image | None = None) -> Image.Image:
    img = base.convert("RGBA")
    w, h = img.size
    pad = int(w * 0.07)
    headline = clean_overlay(headline)
    rtl = bool(_ARABIC.search(headline))

    # Bandeau dégradé sombre en bas pour la lisibilité
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    start = int(h * 0.5)
    for y in range(start, h):
        alpha = int(200 * ((y - start) / (h - start)) ** 1.4)
        sd.line([(0, y), (w, y)], fill=(15, 12, 10, alpha))
    img = Image.alpha_composite(img, shade)
    draw = ImageDraw.Draw(img)

    palette = colors or DEFAULT_COLORS
    accent = _rgb(palette[2] if len(palette) >= 3 else palette[0])  # 3e couleur = accent
    if _luminance(accent) < 60:  # accent trop sombre sur fond sombre
        accent = _rgb(DEFAULT_COLORS[0])

    if headline:
        size = int(w * 0.075)
        for _ in range(6):
            font = _font(size, "Bold", arabic=rtl)
            lines = _wrap(draw, headline, font, w - 2 * pad)
            if len(lines) <= 4:
                break
            size = int(size * 0.85)
        line_h = int(size * (1.45 if rtl else 1.25))
        y = h - pad - int(w * 0.09) - line_h * len(lines)
        bar_w, bar_y = int(w * 0.09), y - int(size * 0.6)
        if rtl:
            draw.rectangle((w - pad - bar_w, bar_y, w - pad, bar_y + 10), fill=accent)
        else:
            draw.rectangle((pad, bar_y, pad + bar_w, bar_y + 10), fill=accent)
        for line in lines:
            if rtl:
                _draw_text(draw, (w - pad, y), line, font, (255, 255, 255), anchor="ra", rtl=True)
            else:
                _draw_text(draw, (pad, y), line, font, (255, 255, 255))
            y += line_h

    brand_font = _font(int(w * 0.03), "SemiBold", arabic=bool(_ARABIC.search(brand)))
    by = h - pad + int(w * 0.005)
    brand_fill = (255, 255, 255, 215)
    if rtl:
        _draw_text(draw, (w - pad, by), brand.upper(), brand_font, brand_fill, anchor="rd", rtl=True)
    else:
        _draw_text(draw, (pad, by), brand.upper(), brand_font, brand_fill, anchor="ld")

    if logo is not None:
        logo = logo.convert("RGBA")
        max_side = int(w * 0.14)
        logo.thumbnail((max_side, max_side), Image.LANCZOS)
        plate = Image.new("RGBA", (logo.width + 24, logo.height + 24), (255, 255, 255, 230))
        mask = Image.new("L", plate.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, *plate.size), radius=18, fill=255)
        x = pad if rtl else w - pad - plate.width
        img.paste(plate, (x, pad), mask)
        img.paste(logo, (x + 12, pad + 12), logo)
    return img.convert("RGB")


def create_visual(*, prompt: str, ratio: str, headline: str, brand: str, colors: list[str],
                  logo_path: Path | None = None, settings: Settings | None = None,
                  provider: str | None = None, base_path: Path | None = None) -> dict:
    """Génère, compose et enregistre un visuel. Renvoie {path, filename, provider, warning}."""
    settings = settings or get_settings()
    ratio = ratio if ratio in SIZES else "1:1"
    size = SIZES[ratio]
    kind = (provider or settings.image_provider).lower()
    warning = ""
    base = None
    if base_path is not None:  # photo du produit importée par l'utilisateur
        base = _cover(Image.open(base_path), size)
        kind = "photo"
    elif kind in PROVIDERS:
        full_prompt = (f"{prompt}. High quality marketing photograph, natural light, no text, "
                       "no letters, no watermark, no logo.")
        try:
            base = _cover(PROVIDERS[kind](full_prompt, ratio, settings), size)
        except (ImageError, OSError, httpx.HTTPError, KeyError) as exc:
            warning = f"Génération d'image indisponible ({exc}). Visuel graphique utilisé à la place."
            kind = "template"
    if base is None:
        kind = "template"
        base = template_background(size, colors, seed=headline + brand)

    logo = None
    if logo_path and logo_path.exists():
        try:
            logo = Image.open(logo_path)
        except OSError:
            logo = None
    final = compose(base, headline=headline, brand=brand, colors=colors, logo=logo)

    out_dir = Path(settings.media_dir) / "visuals"
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    final.save(out_dir / filename, "JPEG", quality=90, optimize=True)
    return {"path": f"/media/visuals/{filename}", "provider": kind, "warning": warning}
