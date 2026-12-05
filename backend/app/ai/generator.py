"""Service de génération : prompt → LLM → JSON → validation → régénération si besoin → journal."""
import json
import re
import time
from dataclasses import dataclass

from pydantic import ValidationError

from app.ai.llm import LLMError, LLMProvider
from app.ai.mock import mock_variants
from app.ai.platforms import MarketingContent, check_constraints
from app.ai.prompts import SYSTEM_PROMPT, GenerationContext, build_user_prompt

MAX_ATTEMPTS = 3  # 1 essai + 2 régénérations automatiques


@dataclass
class ValidVariant:
    content: MarketingContent
    warnings: list[str]


@dataclass
class GenerationResult:
    variants: list[ValidVariant]
    prompt: str
    raw_response: str
    attempts: int
    latency_ms: int


def extract_json(raw: str) -> dict:
    """Tolère les blocs ```json``` ou du texte autour de l'objet JSON."""
    text = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


def parse_variants(raw: str, platform: str, content_type: str) -> tuple[list[ValidVariant], list[str]]:
    """Renvoie les variantes valides et la liste des problèmes rencontrés."""
    problems: list[str] = []
    try:
        data = extract_json(raw)
    except json.JSONDecodeError as exc:
        return [], [f"JSON invalide : {exc.msg}"]

    items = data.get("variants") if isinstance(data, dict) else data
    if isinstance(data, dict) and items is None and "text" in data:
        items = [data]
    if not isinstance(items, list):
        return [], ["La clé « variants » doit contenir une liste."]

    valid: list[ValidVariant] = []
    for i, item in enumerate(items, start=1):
        try:
            content = MarketingContent.model_validate(item)
        except ValidationError as exc:
            problems.append(f"Variante {i} : format invalide ({exc.error_count()} erreur(s)).")
            continue
        errors, warnings = check_constraints(content, platform, content_type)
        if errors:
            problems.append(f"Variante {i} : " + " ".join(errors))
            continue
        valid.append(ValidVariant(content, warnings))
    return valid, problems


def generate(provider: LLMProvider, ctx: GenerationContext) -> GenerationResult:
    user_prompt = build_user_prompt(ctx)
    prompt = user_prompt
    raw = ""
    valid: list[ValidVariant] = []
    start = time.perf_counter()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        raw = provider.complete_json(SYSTEM_PROMPT, prompt, mock=lambda: mock_variants(ctx))
        valid, problems = parse_variants(raw, ctx.platform, ctx.content_type)
        if len(valid) >= ctx.variants or (valid and attempt == MAX_ATTEMPTS):
            break
        if attempt < MAX_ATTEMPTS:
            # Retour d'erreur au modèle pour qu'il corrige sa sortie
            prompt = (
                user_prompt
                + "\n\n## Correction demandée\nTa réponse précédente posait ces problèmes :\n- "
                + "\n- ".join(problems or ["nombre de variantes insuffisant"])
                + "\nRenvoie un JSON corrigé et complet."
            )
    else:
        attempt = MAX_ATTEMPTS

    latency_ms = int((time.perf_counter() - start) * 1000)
    if not valid:
        raise LLMError("Le modèle n'a produit aucune variante valide après plusieurs essais.")
    return GenerationResult(valid[: ctx.variants], prompt, raw, attempt, latency_ms)
