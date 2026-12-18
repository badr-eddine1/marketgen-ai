"""Autocorrection guidée par le juge.

Une variante dont le ton (ou le score global) passe sous le seuil est réécrite une fois : le modèle
reçoit la variante, les notes du juge et sa suggestion, avec la consigne de corriger ces points sans
changer les faits. La nouvelle version est réévaluée et n'est retenue que si son score est meilleur.
"""
import dataclasses
import json

from app.ai.generator import parse_variants
from app.ai.llm import LLMError, LLMProvider
from app.ai.platforms import MarketingContent
from app.ai.prompts import SYSTEM_PROMPT, GenerationContext, build_user_prompt

WATCHED = ("ton", "clarte", "pertinence_cible", "coherence_marque")


def needs_refine(evaluation: dict, threshold: float) -> bool:
    if not evaluation.get("judge"):
        return False  # sans avis du juge LLM, pas de critique sur laquelle s'appuyer
    ton = evaluation["criteria"].get("ton", {}).get("score")
    return evaluation["total"] < threshold or (ton is not None and ton < threshold)


def critique_block(evaluation: dict, threshold: float) -> str:
    weak = [f"{c['label']} : {c['score']}/10" for k, c in evaluation["criteria"].items()
            if c["score"] < threshold + 1 and (k in WATCHED or c["score"] < threshold)]
    lines = [
        "## Critique du directeur de création",
        f"Score actuel : {evaluation['total']}/10.",
        *(f"- {w}" for w in weak),
    ]
    if evaluation.get("suggestion"):
        lines.append(f"Suggestion : {evaluation['suggestion']}")
    lines.append(
        "Réécris CE contenu en corrigeant ces points, en priorité le respect du ton demandé. "
        "Garde les faits, le produit, le prix et l'appel à l'action ; n'ajoute aucune information "
        "absente des données. Réponds avec une seule variante."
    )
    return "\n".join(lines)


def refine(provider: LLMProvider, ctx: GenerationContext, content: MarketingContent, evaluation: dict,
           threshold: float) -> MarketingContent | None:
    rctx = dataclasses.replace(ctx, variants=1, previous=content.model_dump(),
                               instructions=(ctx.instructions or ""))
    prompt = build_user_prompt(rctx) + "\n\n" + critique_block(evaluation, threshold)
    try:
        raw = provider.complete_json(SYSTEM_PROMPT, prompt,
                                     mock=lambda: json.dumps({"variants": [content.model_dump()]},
                                                             ensure_ascii=False))
    except LLMError:
        return None
    valid, _ = parse_variants(raw, ctx.platform, ctx.content_type)
    return valid[0].content if valid else None
