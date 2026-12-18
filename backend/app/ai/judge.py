"""Évaluation automatique des variantes (IA-5).

Score sur 10 = 60 % jugement LLM (ton, clarté, pertinence cible, cohérence marque)
             + 40 % règles objectives (longueur, hashtags, appel à l'action, accroche).
Chaque juge reçoit toutes les variantes en un seul appel (coût maîtrisé) et renvoie du JSON.
Plusieurs juges (JUDGE_MODELS) peuvent noter les mêmes variantes : leurs notes sont moyennées et leur
désaccord est mesuré, ce qui limite l'auto-complaisance d'un modèle qui se note lui-même.
"""
import json
import re

from pydantic import BaseModel, Field, ValidationError

from app.ai.generator import extract_json
from app.ai.llm import LLMError, LLMProvider, describe
from app.ai.mock import mock_judge
from app.ai.platforms import PLATFORMS, MarketingContent
from app.ai.prompts import LANGUAGES, TONES, GenerationContext

LLM_CRITERIA = {
    "ton": "Respect du ton demandé",
    "clarte": "Clarté du message",
    "pertinence_cible": "Pertinence pour la cible",
    "coherence_marque": "Cohérence avec la marque",
}
RULE_CRITERIA = {
    "longueur": "Longueur adaptée à la plateforme",
    "hashtags": "Hashtags adaptés",
    "cta": "Appel à l'action",
    "accroche": "Accroche efficace",
}
LLM_WEIGHT = 0.6
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")

JUDGE_SYSTEM = (
    "Tu es un directeur de création exigeant qui évalue des contenus marketing pour les réseaux "
    "sociaux. Tu notes objectivement, sans complaisance, de 0 à 10, et tu réponds UNIQUEMENT en JSON."
)


class _Eval(BaseModel):
    index: int
    ton: float = Field(ge=0, le=10)
    clarte: float = Field(ge=0, le=10)
    pertinence_cible: float = Field(ge=0, le=10)
    coherence_marque: float = Field(ge=0, le=10)
    suggestion: str = ""


def _range_score(value: float, lo: float, hi: float, tolerance: float) -> float:
    """10 dans [lo, hi], décroît linéairement jusqu'à 0 à `tolerance` en dehors."""
    if lo <= value <= hi:
        return 10.0
    gap = lo - value if value < lo else value - hi
    return max(0.0, 10.0 * (1 - gap / tolerance))


def rule_scores(content: MarketingContent, platform: str, content_type: str) -> dict[str, float]:
    rules = PLATFORMS[platform]
    length = len(content.full_text())
    if content_type == "post":
        lo, hi = rules.ideal_chars
        longueur = _range_score(length, lo, hi, max(lo, hi * 0.6))
        h_lo, h_hi = rules.hashtags
        hashtags = _range_score(len(content.hashtags), h_lo, h_hi, 6)
    elif content_type == "slogan":
        longueur = _range_score(len(content.text.split()), 2, 10, 8)
        hashtags = 10.0
    else:
        longueur = _range_score(length, 30, rules.max_chars, rules.max_chars)
        hashtags = 10.0 if len(content.hashtags) <= rules.hashtags[1] + 3 else 6.0
    cta = 10.0 if content.cta.strip() else (6.0 if content_type in ("slogan", "legende") else 2.0)
    hook = (content.hook or content.text.split("\n")[0]).strip()
    accroche = _range_score(len(hook), 15, 110, 120)
    if re.search(r"[?!؟]", hook) or _EMOJI.search(hook):
        accroche = min(10.0, accroche + 1.5)
    return {"longueur": round(longueur, 1), "hashtags": round(hashtags, 1), "cta": cta,
            "accroche": round(accroche, 1)}


def _judge_prompt(ctx: GenerationContext, contents: list[MarketingContent]) -> str:
    rules = PLATFORMS[ctx.platform]
    audience = ctx.audience or {}
    lines = [
        f"Marque : {ctx.brand_name} ({ctx.sector}). {ctx.description}",
        f"Valeurs : {ctx.values}",
        f"Ton attendu : {TONES.get(ctx.tone, ctx.tone)}",
        f"Plateforme : {rules.label} — {rules.style}",
        f"Cible : {audience.get('age_range', '')} {', '.join(audience.get('interests') or [])} "
        f"{audience.get('region', '')}".strip(),
        f"Objectif : {ctx.objective}. Langue : {LANGUAGES.get(ctx.language, ctx.language)}.",
        "",
        "Variantes à évaluer :",
    ]
    for i, c in enumerate(contents):
        lines.append(f"[{i}] {c.full_text()}")
    lines += [
        "",
        "Pour chaque variante, note de 0 à 10 : ton, clarte, pertinence_cible, coherence_marque, et "
        "donne UNE suggestion d'amélioration concrète en français (une phrase). Réponds avec :",
        json.dumps({"evaluations": [{"index": 0, "ton": 0, "clarte": 0, "pertinence_cible": 0,
                                     "coherence_marque": 0, "suggestion": "..."}]}),
    ]
    return "\n".join(lines)


def _ask_judge(provider: LLMProvider, ctx: GenerationContext,
               contents: list[MarketingContent]) -> tuple[dict[int, _Eval], str | None]:
    bodies = [c.model_dump() for c in contents]
    evals: dict[int, _Eval] = {}
    try:
        raw = provider.complete_json(JUDGE_SYSTEM, _judge_prompt(ctx, contents),
                                     mock=lambda: mock_judge(bodies), temperature=0.2)
        data = extract_json(raw)
    except (LLMError, json.JSONDecodeError, AttributeError):
        return {}, None
    for item in (data.get("evaluations", []) if isinstance(data, dict) else []):
        try:
            ev = _Eval.model_validate(item)
        except ValidationError:
            continue
        if 0 <= ev.index < len(contents):
            evals[ev.index] = ev
    return evals, raw


def evaluate(judges: LLMProvider | list[LLMProvider] | None, ctx: GenerationContext,
             contents: list[MarketingContent]) -> tuple[list[dict], str | None]:
    """Renvoie (une évaluation par contenu, réponse brute du premier juge ou None).

    `judges` : un fournisseur, une liste de fournisseurs (notes moyennées) ou None.
    Si aucun juge ne répond, le score repose uniquement sur les règles objectives.
    """
    if judges is None:
        judges = []
    elif not isinstance(judges, list):
        judges = [judges]

    per_judge: list[tuple[str, dict[int, _Eval]]] = []
    first_raw = None
    if contents:
        for judge in judges:
            evals, raw = _ask_judge(judge, ctx, contents)
            if evals:
                per_judge.append((describe(judge), evals))
                first_raw = first_raw or raw

    results = []
    for i, content in enumerate(contents):
        rules = rule_scores(content, ctx.platform, ctx.content_type)
        rule_avg = sum(rules.values()) / len(rules)
        criteria = {k: {"label": RULE_CRITERIA[k], "score": v, "source": "regle"} for k, v in rules.items()}
        answered = [(name, evals[i]) for name, evals in per_judge if i in evals]
        spread = None
        if answered:
            llm_vals = {k: sum(float(getattr(ev, k)) for _, ev in answered) / len(answered) for k in LLM_CRITERIA}
            for k, v in llm_vals.items():
                criteria[k] = {"label": LLM_CRITERIA[k], "score": round(v, 1), "source": "llm"}
            total = LLM_WEIGHT * (sum(llm_vals.values()) / len(llm_vals)) + (1 - LLM_WEIGHT) * rule_avg
            if len(answered) > 1:
                means = [sum(float(getattr(ev, k)) for k in LLM_CRITERIA) / len(LLM_CRITERIA) for _, ev in answered]
                spread = round(max(means) - min(means), 1)
        else:
            total = rule_avg
        suggestion = next((ev.suggestion for _, ev in answered if ev.suggestion), "")
        if not suggestion:
            weakest = min(rules, key=rules.get)
            if rules[weakest] < 8:
                suggestion = {
                    "longueur": "Ajustez la longueur du texte aux habitudes de la plateforme.",
                    "hashtags": "Ajustez le nombre de hashtags à la plateforme.",
                    "cta": "Terminez par un appel à l'action clair.",
                    "accroche": "Rendez la première phrase plus courte et plus intrigante.",
                }[weakest]
        results.append({"total": round(total, 1), "criteria": criteria, "suggestion": suggestion,
                        "judge": bool(answered), "judges": [name for name, _ in answered],
                        "judge_spread": spread})
    return results, first_raw
