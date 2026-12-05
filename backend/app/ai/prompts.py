"""Construction des prompts structurés (IA-1) et exemples multilingues (IA-4).

Le prompt est assemblé à partir de blocs indépendants : identité de marque, extraits de marque
retrouvés par le RAG (IA-3), contenus validés par l'utilisateur (IA-6), produit, cible, règles de la
plateforme, langue et format de sortie.
"""
import json
from dataclasses import dataclass, field

from app.ai.platforms import CONTENT_TYPES, LANGUAGES, OBJECTIVES, PLATFORMS, TONES


@dataclass
class GenerationContext:
    brand_name: str
    sector: str
    description: str
    values: str
    location: str
    tone: str
    platform: str
    content_type: str
    objective: str
    language: str
    variants: int = 3
    product: dict | None = None
    audience: dict | None = None
    instructions: str = ""
    # Régénération : contenu de départ et consigne de modification
    previous: dict | None = None
    brand_examples: list[str] = field(default_factory=list)  # extraits retrouvés par le RAG (IA-3)
    preferred_examples: list[str] = field(default_factory=list)  # contenus validés/édités (IA-6)
    photo: dict | None = None  # analyse d'une photo produit fournie par l'utilisateur


# Exemples courts pour guider le style en darija (few-shot). À enrichir avec ton propre corpus.
LANGUAGE_EXAMPLES: dict[str, list[str]] = {
    "darija": [
        "ماتفوتوش الفرصة! تخفيضات حتى 50% غير هاد السيمانة 🔥",
        "جربو الجديد ديالنا وقولو لينا رأيكم فالكومونتير 👇",
        "التوصيل فابور لجميع المدن ديال المغرب 🇲🇦",
    ],
    "darija_latin": [
        "Matfoutouch l'occasion! Promo 7ta 50% ghir had simana 🔥",
        "Jerbou jdid dyalna w goulou lina ra2ykom f commentaire 👇",
        "Livraison fabor l ga3 lmodon dyal lMaghrib 🇲🇦",
    ],
}

OUTPUT_SCHEMA = {
    "variants": [
        {
            "hook": "string — première phrase d'accroche",
            "text": "string — texte complet prêt à publier, SANS les hashtags",
            "cta": "string — appel à l'action",
            "hashtags": ["#exemple"],
            "image_prompt": "string — description du visuel idéal, en anglais",
            "scenes": [
                {"duration_s": 5, "visual": "string", "voiceover": "string"}
            ],
        }
    ]
}

SYSTEM_PROMPT = (
    "Tu es un expert en marketing digital et en community management, spécialisé dans le "
    "marché marocain et francophone. Tu rédiges des contenus percutants, authentiques et "
    "adaptés à chaque réseau social. Tu n'inventes jamais de caractéristiques, de prix, de "
    "garanties ou de promotions qui ne figurent pas dans les informations fournies. "
    "Tu réponds UNIQUEMENT avec un objet JSON valide, sans texte autour."
)


def _block(title: str, lines: list[str]) -> str:
    content = "\n".join(f"- {line}" for line in lines if line and not line.endswith(": "))
    return f"## {title}\n{content}" if content else ""


def build_user_prompt(ctx: GenerationContext) -> str:
    rules = PLATFORMS[ctx.platform]
    blocks: list[str] = []

    blocks.append(_block("Marque", [
        f"Nom : {ctx.brand_name}",
        f"Secteur : {ctx.sector}",
        f"Description : {ctx.description}",
        f"Valeurs : {ctx.values}",
        f"Localisation : {ctx.location}",
        f"Ton de communication : {TONES.get(ctx.tone, ctx.tone)}",
    ]))

    if ctx.product:
        p = ctx.product
        price = f"{p['price']:g} {p.get('currency', 'MAD')}" if p.get("price") is not None else ""
        blocks.append(_block("Produit / service à promouvoir", [
            f"Nom : {p.get('name', '')}",
            f"Description : {p.get('description', '')}",
            f"Prix : {price}",
            f"Caractéristiques : {', '.join(p.get('features') or [])}",
        ]))

    if ctx.photo:
        ph = ctx.photo
        blocks.append(_block("Photo du produit fournie par l'utilisateur (analysée par un modèle de vision)", [
            f"Produit visible : {ph.get('product_name', '')}",
            f"Description : {ph.get('description', '')}",
            f"Détails visibles : {', '.join(ph.get('features') or [])}",
            f"Couleurs : {', '.join(ph.get('colors') or [])}",
            f"Style : {ph.get('style', '')}",
            f"Usages : {', '.join(ph.get('use_cases') or [])}",
            "La publication accompagnera CETTE photo : décris ce qu'on y voit, n'invente rien d'invisible",
        ]))

    if ctx.audience:
        a = ctx.audience
        blocks.append(_block("Public cible", [
            f"Tranche d'âge : {a.get('age_range', '')}",
            f"Centres d'intérêt : {', '.join(a.get('interests') or [])}",
            f"Région : {a.get('region', '')}",
        ]))

    if ctx.brand_examples:
        examples = "\n\n".join(f"« {e} »" for e in ctx.brand_examples[:5])
        blocks.append(
            "## Extraits de la marque (site, anciens posts, documents)\n"
            "Inspire-toi de leur vocabulaire, de leur ton et des informations factuelles qu'ils "
            "contiennent. Ne les recopie pas.\n" + examples
        )

    if ctx.preferred_examples:
        examples = "\n\n".join(f"« {e} »" for e in ctx.preferred_examples[:3])
        blocks.append(
            "## Contenus déjà validés ou corrigés par l'utilisateur (ses préférences)\n"
            "Reprends leur style, leur longueur et leur structure : ils reflètent ce que l'utilisateur "
            "préfère.\n" + examples
        )

    blocks.append(_block(f"Plateforme : {rules.label}", [
        f"Style attendu : {rules.style}",
        f"Longueur idéale : {rules.ideal_chars[0]} à {rules.ideal_chars[1]} caractères "
        f"(maximum absolu {rules.max_chars})",
        f"Hashtags : entre {rules.hashtags[0]} et {rules.hashtags[1]}, pertinents, mélange "
        "de hashtags génériques, de niche et locaux",
        f"Emojis : {rules.emojis}",
        f"Format du visuel : {rules.image_ratio}",
    ]))

    task = [
        f"Type de contenu : {CONTENT_TYPES[ctx.content_type]}",
        f"Objectif marketing : {OBJECTIVES[ctx.objective]}",
        f"Langue de rédaction : {LANGUAGES[ctx.language]} (hashtags et image_prompt exceptés)",
    ]
    if ctx.content_type != "script":
        task.append("Laisse `scenes` vide.")
    if ctx.instructions:
        task.append(f"Consigne de l'utilisateur : {ctx.instructions}")
    blocks.append(_block("Tâche", task))

    if ctx.language in LANGUAGE_EXAMPLES:
        ex = "\n".join(f"« {e} »" for e in LANGUAGE_EXAMPLES[ctx.language])
        blocks.append(
            "## Exemples de darija marocaine naturelle (registre réseaux sociaux)\n"
            f"{ex}\nÉcris comme un Marocain parle réellement, pas une traduction littérale."
        )

    if ctx.previous:
        blocks.append(
            "## Contenu existant à réécrire\n"
            + json.dumps(ctx.previous, ensure_ascii=False, indent=2)
            + "\nApplique la consigne de l'utilisateur à ce contenu en gardant ce qui fonctionne."
        )

    blocks.append(
        f"## Format de réponse\nGénère exactement {ctx.variants} variante(s) réellement "
        "différentes (angle, accroche ou structure). Réponds avec ce JSON :\n"
        + json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, indent=2)
    )

    return "\n\n".join(b for b in blocks if b)
