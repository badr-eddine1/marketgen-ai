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
    learned_preferences: list[str] = field(default_factory=list)  # règles apprises des retouches (IA-6)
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

# Ce que chaque ton implique concrètement (le critère « ton » était le plus faible de l'évaluation).
TONE_GUIDES: dict[str, tuple[str, str]] = {
    "professionnel": ("vouvoiement, phrases complètes, faits et bénéfices concrets, vocabulaire précis",
                      "argot, points d'exclamation en série, promesses vagues"),
    "amical": ("tutoiement ou vouvoiement chaleureux selon la langue, « nous » de la marque, "
               "questions à la communauté, mots simples et proches",
               "jargon, ton commercial agressif, formules froides ou administratives"),
    "humoristique": ("une vraie chute ou un jeu de mots lié au produit, situations du quotidien marocain",
                     "humour qui moque le client, blagues sans rapport avec le produit"),
    "luxe": ("phrases courtes et posées, vocabulaire sensoriel (matière, savoir-faire), rareté",
             "« promo », « pas cher », plus d'un emoji, majuscules et points d'exclamation"),
    "jeune": ("phrases très courtes, rythme, références réseaux sociaux, emojis expressifs",
              "paragraphes longs, ton institutionnel, expressions datées"),
    "inspirant": ("une histoire ou une valeur, verbes d'action, projection positive du client",
                  "superlatifs creux, injonctions culpabilisantes"),
}

# Structures qui fonctionnent par plateforme (guident la forme sans être recopiées).
PLATFORM_PATTERNS: dict[str, str] = {
    "instagram": "Accroche (une ligne, avec émotion ou question) → 2 à 4 lignes courtes aérées sur le "
                 "bénéfice → détail concret (matière, prix, livraison) → appel à l'action → hashtags.",
    "facebook": "Question ou situation du quotidien → réponse apportée par le produit → informations "
                "pratiques (prix, livraison, adresse) → invitation à commenter ou à écrire en message.",
    "linkedin": "Constat ou chiffre → histoire ou coulisses de l'entreprise → valeur apportée "
                "(2 à 3 paragraphes courts) → question ouverte au réseau → 3 à 5 hashtags.",
    "tiktok": "Accroche de 8 mots maximum qui crée la curiosité (« POV : », « 3 raisons de… », "
              "« Personne ne parle de… ») → 2 ou 3 lignes très courtes au style oral → appel à l'action "
              "de 5 mots maximum. Une seule idée par vidéo. Pour un script : 3 à 5 scènes, la première "
              "de 2 à 3 secondes avec l'accroche à l'écran, durée totale 15 à 30 secondes.",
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


def _current_length(body: dict) -> int:
    try:
        from app.ai.platforms import MarketingContent
        return len(MarketingContent.model_validate(body).full_text())
    except Exception:
        return len(str(body.get("text", "")))


def _length_rules(content_type: str, rules) -> list[str]:
    """Longueur et hashtags selon le type de contenu (le type prime sur la plateforme)."""
    lo, hi = rules.ideal_chars
    if content_type == "slogan":
        return ["Longueur : `text` = UNE seule phrase de 2 à 10 mots, sans paragraphe ni emoji superflu ; "
                "`hook` = une phrase courte qui l'introduit",
                "Hashtags : 0 à 2, uniquement la marque"]
    if content_type == "legende":
        return [f"Longueur : 40 à 220 caractères au total (maximum absolu {rules.max_chars})",
                f"Hashtags : au plus {rules.hashtags[1]}"]
    if content_type == "description":
        return [f"Longueur : 300 à 900 caractères (maximum absolu {rules.max_chars})",
                "Hashtags : 0 à 3"]
    return [f"Longueur : {lo} à {hi} caractères AU TOTAL, texte + CTA + hashtags compris "
            f"(maximum absolu {rules.max_chars}). Vise plutôt {int(lo + (hi - lo) * 0.7)} : "
            "au-delà de {hi}, raccourcis le texte.".replace("{hi}", str(hi)),
            f"Hashtags : entre {rules.hashtags[0]} et {rules.hashtags[1]}, pertinents, mélange "
            "de hashtags génériques, de niche et locaux"]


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
    if ctx.tone in TONE_GUIDES:
        do, dont = TONE_GUIDES[ctx.tone]
        blocks.append(_block("Respect du ton (critère évalué)", [f"À faire : {do}", f"À éviter : {dont}"]))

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
            "Reprends leur style et leur structure : ils reflètent ce que l'utilisateur préfère.\n"
            + examples
        )

    if ctx.learned_preferences:
        blocks.append(_block(
            "Préférences apprises de cet utilisateur (d'après ses retouches et ses choix) — à respecter",
            ctx.learned_preferences))

    blocks.append(_block(f"Plateforme : {rules.label}", [
        f"Style attendu : {rules.style}",
        *_length_rules(ctx.content_type, rules),
        f"Emojis : {rules.emojis}",
        f"Format du visuel : {rules.image_ratio}",
        f"Structure qui fonctionne : {PLATFORM_PATTERNS.get(ctx.platform, '')}",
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
        task.append("La consigne de l'utilisateur prime sur les indications de longueur et de style "
                    "ci-dessus.")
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
            + f"\nCe contenu fait {_current_length(ctx.previous)} caractères (texte + CTA + hashtags). "
            "Applique la consigne de l'utilisateur à ce contenu en gardant ce qui fonctionne : "
            "« plus court » veut dire nettement moins de caractères que ce chiffre, "
            "« plus long » nettement plus."
        )

    blocks.append(
        f"## Format de réponse\nGénère exactement {ctx.variants} variante(s) réellement "
        "différentes (angle, accroche ou structure). Réponds avec ce JSON :\n"
        + json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, indent=2)
    )

    return "\n\n".join(b for b in blocks if b)
