"""Règles par plateforme et schéma de sortie structurée (IA-2).

Le LLM doit renvoyer du JSON conforme à `MarketingContent`. Les contraintes propres à chaque
plateforme (longueur, nombre de hashtags…) sont vérifiées ensuite par `check_constraints` :
une violation bloquante déclenche une régénération, une violation mineure devient un avertissement.
"""
from dataclasses import dataclass

from pydantic import BaseModel, Field, field_validator


@dataclass(frozen=True)
class PlatformRules:
    label: str
    max_chars: int          # limite technique de la plateforme
    ideal_chars: tuple[int, int]  # longueur recommandée pour un post
    hashtags: tuple[int, int]     # nombre de hashtags recommandé (min, max)
    emojis: str
    style: str
    image_ratio: str


PLATFORMS: dict[str, PlatformRules] = {
    "instagram": PlatformRules(
        label="Instagram",
        max_chars=2200,
        ideal_chars=(125, 600),
        hashtags=(5, 15),
        emojis="2 à 5 emojis bien placés",
        style="Accroche forte dans la première ligne (visible avant « plus »), phrases courtes, "
              "sauts de ligne aérés, ton visuel et émotionnel.",
        image_ratio="4:5",
    ),
    "facebook": PlatformRules(
        label="Facebook",
        max_chars=63206,
        ideal_chars=(80, 500),
        hashtags=(0, 3),
        emojis="1 à 3 emojis",
        style="Ton conversationnel et communautaire, peut poser une question pour susciter les "
              "commentaires, informations pratiques (prix, adresse, livraison).",
        image_ratio="1:1",
    ),
    "linkedin": PlatformRules(
        label="LinkedIn",
        max_chars=3000,
        ideal_chars=(400, 1300),
        hashtags=(3, 5),
        emojis="0 à 2 emojis, sobres",
        style="Ton professionnel et crédible, valeur apportée, chiffres ou preuves, structure en "
              "paragraphes courts, pas de langage familier.",
        image_ratio="1:1",
    ),
    "tiktok": PlatformRules(
        label="TikTok",
        max_chars=2200,
        ideal_chars=(50, 300),
        hashtags=(3, 6),
        emojis="2 à 4 emojis",
        style="Très court, dynamique, ton jeune et direct, tendance, accroche dès les 3 premières "
              "secondes.",
        image_ratio="9:16",
    ),
}

CONTENT_TYPES: dict[str, str] = {
    "post": "une publication complète pour le réseau social",
    "slogan": "un slogan court et mémorable (10 mots maximum) dans `text`, avec une phrase "
              "d'accroche dans `hook`",
    "description": "une description produit persuasive et optimisée SEO (bénéfices avant "
                   "caractéristiques)",
    "script": "un script de vidéo courte (15 à 45 secondes) découpé en scènes dans `scenes`, "
              "`text` résume la vidéo en légende",
    "legende": "une légende courte pour accompagner une photo",
}

OBJECTIVES: dict[str, str] = {
    "notoriete": "faire connaître la marque et ses valeurs",
    "vente": "déclencher l'achat immédiat",
    "promotion": "mettre en avant une offre limitée dans le temps",
    "engagement": "susciter des réactions, commentaires et partages",
    "lancement": "annoncer un nouveau produit et créer l'attente",
}

LANGUAGES: dict[str, str] = {
    "fr": "français",
    "en": "anglais",
    "ar": "arabe standard moderne (écriture arabe)",
    "darija": "darija marocaine écrite en caractères arabes",
    "darija_latin": "darija marocaine écrite en caractères latins (arabizi, ex. « 3 », « 7 », « 9 »)",
}

TONES: dict[str, str] = {
    "professionnel": "professionnel, précis et rassurant",
    "amical": "chaleureux, proche et bienveillant",
    "humoristique": "drôle, léger, avec des jeux de mots",
    "luxe": "élégant, raffiné, exclusif, sans excès d'emojis",
    "jeune": "dynamique, décontracté, dans les codes des réseaux sociaux",
    "inspirant": "motivant, porteur de sens et de valeurs",
}


class Scene(BaseModel):
    duration_s: int = Field(ge=1, le=60)
    visual: str
    voiceover: str


class MarketingContent(BaseModel):
    """Format unique renvoyé par le LLM, quelle que soit la plateforme."""

    hook: str = Field(description="Première phrase d'accroche")
    text: str = Field(description="Texte principal prêt à publier (sans les hashtags)")
    cta: str = Field(default="", description="Appel à l'action")
    hashtags: list[str] = Field(default_factory=list)
    image_prompt: str = Field(default="", description="Description du visuel idéal, en anglais")
    scenes: list[Scene] = Field(default_factory=list)

    @field_validator("hashtags")
    @classmethod
    def normalize_hashtags(cls, tags: list[str]) -> list[str]:
        seen: list[str] = []
        for tag in tags:
            clean = "#" + tag.strip().lstrip("#").replace(" ", "")
            if len(clean) > 1 and clean.lower() not in {t.lower() for t in seen}:
                seen.append(clean)
        return seen

    def full_text(self) -> str:
        parts = [self.text.strip()]
        if self.cta and self.cta.strip() not in self.text:
            parts.append(self.cta.strip())
        if self.hashtags:
            parts.append(" ".join(self.hashtags))
        return "\n\n".join(p for p in parts if p)


def check_constraints(
    content: MarketingContent, platform: str, content_type: str
) -> tuple[list[str], list[str]]:
    """Renvoie (erreurs bloquantes, avertissements)."""
    rules = PLATFORMS[platform]
    errors: list[str] = []
    warnings: list[str] = []
    length = len(content.full_text())

    if not content.text.strip():
        errors.append("Le texte principal est vide.")
    if length > rules.max_chars:
        errors.append(f"{length} caractères : dépasse la limite {rules.label} ({rules.max_chars}).")

    if content_type == "post":
        lo, hi = rules.ideal_chars
        if length < lo:
            warnings.append(f"Texte court pour {rules.label} ({length} car., idéal {lo}–{hi}).")
        elif length > hi:
            warnings.append(f"Texte long pour {rules.label} ({length} car., idéal {lo}–{hi}).")
        h_lo, h_hi = rules.hashtags
        n = len(content.hashtags)
        if n > h_hi + 5:
            errors.append(f"{n} hashtags : beaucoup trop pour {rules.label} (max {h_hi}).")
        elif not h_lo <= n <= h_hi:
            warnings.append(f"{n} hashtags (recommandé {h_lo}–{h_hi} sur {rules.label}).")
        if not content.cta.strip():
            warnings.append("Aucun appel à l'action.")

    if content_type == "slogan" and len(content.text.split()) > 12:
        warnings.append("Slogan long (plus de 12 mots).")
    if content_type == "script" and not content.scenes:
        errors.append("Le script vidéo ne contient aucune scène.")

    return errors, warnings
