"""Variables explicatives du modèle d'engagement (IA-7), partagées entre entraînement et API.

Toutes les variables sont indépendantes de la langue (structure du post, timing, plateforme), ce
qui permet d'appliquer le même modèle au français, à l'arabe et à la darija.
"""
import re

PLATFORMS = ["instagram", "facebook", "linkedin", "tiktok"]

_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐⬆↔-↪]")
_HASHTAG = re.compile(r"#\w+", re.UNICODE)
_MENTION = re.compile(r"@\w+", re.UNICODE)
_NUMBER = re.compile(r"\d")
_PRICE = re.compile(r"\d[\d\s.,]*\s?(?:dh|dhs|mad|درهم|€|\$)", re.IGNORECASE)
_CTA_WORDS = re.compile(
    r"command|achet|réserv|reserv|découvr|inscri|cliqu|lien en bio|link in bio|dm|message|"
    r"order|shop|buy|book|اطلب|طلبو|تواصل|راسلونا|صيفطو|tlbo|sifto",
    re.IGNORECASE,
)

FEATURE_NAMES = [
    "n_chars", "n_words", "n_lines", "n_hashtags", "n_emojis", "n_mentions",
    "has_question", "has_exclamation", "has_cta", "has_number", "has_price",
    "hook_chars", "upper_ratio", "hour", "is_evening", "is_lunch", "is_weekend",
] + [f"platform_{p}" for p in PLATFORMS]

FEATURE_LABELS = {
    "n_chars": "Longueur du texte", "n_words": "Nombre de mots", "n_lines": "Nombre de lignes",
    "n_hashtags": "Nombre de hashtags", "n_emojis": "Nombre d'emojis", "n_mentions": "Mentions @",
    "has_question": "Question posée", "has_exclamation": "Point d'exclamation",
    "has_cta": "Appel à l'action", "has_number": "Chiffres dans le texte", "has_price": "Prix affiché",
    "hook_chars": "Longueur de l'accroche", "upper_ratio": "Part de majuscules",
    "hour": "Heure de publication", "is_evening": "Publication en soirée",
    "is_lunch": "Publication à midi", "is_weekend": "Publication le week-end",
    **{f"platform_{p}": f"Plateforme {p.capitalize()}" for p in PLATFORMS},
}


def extract_features(text: str, platform: str, hour: int = 19, weekday: int = 2,
                     hook: str = "") -> dict[str, float]:
    """`text` = texte complet publié (avec CTA et hashtags). `weekday` : 0 = lundi."""
    letters = [c for c in text if c.isalpha()]
    first_line = hook or text.strip().split("\n")[0]
    feats = {
        "n_chars": len(text),
        "n_words": len(text.split()),
        "n_lines": text.count("\n") + 1,
        "n_hashtags": len(_HASHTAG.findall(text)),
        "n_emojis": len(_EMOJI.findall(text)),
        "n_mentions": len(_MENTION.findall(text)),
        "has_question": int(bool(re.search(r"[?؟]", text))),
        "has_exclamation": int("!" in text),
        "has_cta": int(bool(_CTA_WORDS.search(text))),
        "has_number": int(bool(_NUMBER.search(text))),
        "has_price": int(bool(_PRICE.search(text))),
        "hook_chars": len(first_line),
        "upper_ratio": round(sum(c.isupper() for c in letters) / len(letters), 3) if letters else 0.0,
        "hour": hour,
        "is_evening": int(18 <= hour <= 22),
        "is_lunch": int(12 <= hour <= 13),
        "is_weekend": int(weekday >= 5),
    }
    for p in PLATFORMS:
        feats[f"platform_{p}"] = int(platform == p)
    return {name: float(feats[name]) for name in FEATURE_NAMES}
