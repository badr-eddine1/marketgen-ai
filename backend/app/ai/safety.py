"""Garde-fous avant publication (section 4.10 du cahier des charges).

Détecte les allégations risquées (santé, garanties absolues, superlatifs invérifiables) et les
informations commerciales probablement inventées par le modèle (prix, remises absents des données).
Ce sont des avertissements : l'utilisateur reste décisionnaire.
"""
import re

RISKY_PATTERNS: list[tuple[str, str]] = [
    (r"\bgu[ée]ri[rts]?\b|\bsoign(?:e|ent|ez|er)\s+(?:le|la|les|l'|vos|votre|ton|ta|tes|mal|douleur)|\btraite(?:ment)? (?:le|la|les) (?:cancer|diab[eè]te)", "Allégation santé"),
    (r"\bmiracle|miraculeu\w*", "Promesse « miracle »"),
    (r"100\s?%\s?(?:garanti|efficace|naturel|bio|sûr|sur)\b|garanti(?:e|s)? à vie|z[ée]ro risque|sans aucun risque",
     "Garantie absolue"),
    (r"perd(?:re|ez|s)? \d+\s?kg|maigrir (?:vite|rapidement)", "Promesse de perte de poids"),
    (r"\ble meilleur (?:du|au) (?:monde|maroc)\b|\bn[°o]\s?1 (?:mondial|au maroc)\b", "Superlatif invérifiable"),
    (r"\bcures?\b|\bguaranteed\b|\brisk[- ]free\b|\bbest in the world\b", "Claim risqué (EN)"),
    (r"يشفي|علاج نهائي|مضمون 100|مضمونة 100|معجزة", "Allégation risquée (AR)"),
]

_PRICE = re.compile(r"(\d[\d\s.,]*)\s?(?:dh|dhs|mad|درهم|dirhams?|€|eur)\b", re.IGNORECASE)
_PERCENT = re.compile(r"(?<![\d.,])[-–]?\s?(\d{1,2})\s?%")  # pas « 00 % » au milieu de « 100 % »


def _num(value: str) -> float | None:
    try:
        return float(value.replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def check_content(text: str, *, product_price: float | None = None, context_text: str = "") -> list[str]:
    """Renvoie la liste des avertissements pour `text`.

    `context_text` contient tout ce que l'utilisateur a fourni (consigne, description, extraits de
    marque) : un prix ou une remise qui y figure n'est pas considéré comme inventé.
    """
    warnings: list[str] = []
    lowered = text.lower()
    for pattern, label in RISKY_PATTERNS:
        match = re.search(pattern, lowered)
        if match:
            warnings.append(f"{label} à vérifier : « {match.group(0)} ».")

    known_numbers = {_num(m) for m in re.findall(r"\d[\d\s.,]*", context_text)}
    if product_price is not None:
        known_numbers.add(float(product_price))
    for m in _PRICE.finditer(text):
        value = _num(m.group(1))
        if value is not None and value not in known_numbers:
            warnings.append(f"Prix « {m.group(0).strip()} » absent des données fournies : risque d'invention.")
    for m in _PERCENT.finditer(text):
        value = _num(m.group(1))
        if value is not None and value not in known_numbers and value != 100:
            warnings.append(f"Remise « {m.group(0).strip()} » non mentionnée dans votre demande.")
    return list(dict.fromkeys(warnings))
