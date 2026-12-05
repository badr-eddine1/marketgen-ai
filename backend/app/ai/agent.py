"""Agent planificateur de campagne (IA-8).

Fonctionne en deux temps, avec validation humaine entre les deux :

1. PLANIFIER : à partir d'un objectif en langage naturel (« lancer mon nouveau produit sur 2
   semaines »), le LLM produit un plan structuré (JSON validé) : publications, dates, heures,
   plateformes, types, thèmes et angles. L'utilisateur peut modifier le plan.
2. EXÉCUTER : l'agent enchaîne ses outils pour chaque publication du plan
   (contexte de marque + RAG → génération → évaluation → prédiction d'engagement → planification)
   et renvoie la trace de chaque appel d'outil.
"""
import json
import time
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.ai.generator import extract_json
from app.ai.llm import LLMError, LLMProvider
from app.ai.mock import mock_plan

Platform = Literal["instagram", "facebook", "linkedin", "tiktok"]
ContentType = Literal["post", "slogan", "description", "script", "legende"]
Objective = Literal["notoriete", "vente", "promotion", "engagement", "lancement"]
MAX_ITEMS = 21


class PlanItem(BaseModel):
    day_offset: int = Field(ge=0, le=90)
    time: str = "19:00"
    platform: Platform
    content_type: ContentType = "post"
    objective: Objective = "engagement"
    theme: str = Field(min_length=2, max_length=200)
    angle: str = Field(default="", max_length=400)

    @field_validator("time")
    @classmethod
    def valid_time(cls, v: str) -> str:
        try:
            h, m = (int(x) for x in v.strip().split(":")[:2])
        except ValueError:
            return "19:00"
        return f"{min(max(h, 0), 23):02d}:{min(max(m, 0), 59):02d}"


class CampaignPlan(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    summary: str = ""
    items: list[PlanItem] = Field(min_length=1, max_length=MAX_ITEMS)


PLANNER_SYSTEM = (
    "Tu es un stratège en marketing digital. Tu construis des calendriers éditoriaux réalistes, "
    "progressifs et variés pour les réseaux sociaux. Tu réponds UNIQUEMENT en JSON valide."
)


def build_plan_prompt(*, brand: dict, goal: str, start: date, days: int, platforms: list[str],
                      posts_per_week: int, language: str, products: list[dict]) -> str:
    n_posts = max(1, min(MAX_ITEMS, round(days / 7 * posts_per_week)))
    product_lines = "\n".join(
        f"- {p['name']}" + (f" ({p['price']:g} MAD)" if p.get("price") is not None else "")
        + (f" : {p['description']}" if p.get("description") else "")
        for p in products
    ) or "- (aucun produit renseigné)"
    schema = {
        "name": "Nom court de la campagne",
        "summary": "Stratégie en 2 phrases",
        "items": [{"day_offset": 0, "time": "19:00", "platform": "instagram", "content_type": "post",
                   "objective": "notoriete", "theme": "Sujet de la publication",
                   "angle": "Angle créatif et message clé"}],
    }
    return f"""## Marque
- Nom : {brand['name']} — secteur : {brand['sector']}
- Description : {brand['description']}
- Ton : {brand['tone']} — localisation : {brand['location']}

## Produits
{product_lines}

## Objectif de la campagne
{goal}

## Contraintes
- Début : {start.isoformat()} ({['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche'][start.weekday()]}), durée : {days} jours
- Plateformes : {', '.join(platforms)} (répartir intelligemment selon la plateforme)
- Environ {n_posts} publications au total (maximum {MAX_ITEMS})
- Langue des futures publications : {language}
- `day_offset` = nombre de jours après la date de début (0 à {days - 1})
- Heures adaptées aux habitudes du public marocain (midi, soirée), varier les jours
- Progression narrative : teasing → annonce → preuves (coulisses, avis) → offre → dernier rappel
- `content_type` parmi : post, slogan, description, script (vidéo courte), legende
- `objective` parmi : notoriete, vente, promotion, engagement, lancement
- Ne pas inventer de promotion chiffrée si l'objectif n'en mentionne pas

Réponds avec ce JSON :
{json.dumps(schema, ensure_ascii=False, indent=2)}"""


def make_plan(provider: LLMProvider, *, brand: dict, goal: str, start: date, days: int,
              platforms: list[str], posts_per_week: int, language: str,
              products: list[dict]) -> tuple[CampaignPlan, str]:
    prompt = build_plan_prompt(brand=brand, goal=goal, start=start, days=days, platforms=platforms,
                               posts_per_week=posts_per_week, language=language, products=products)
    mock = lambda: mock_plan(brand=brand["name"], goal=goal, start=start, days=days,  # noqa: E731
                             platforms=platforms, posts_per_week=posts_per_week,
                             product_names=[p["name"] for p in products])
    last_error = ""
    for _ in range(2):
        raw = provider.complete_json(PLANNER_SYSTEM, prompt, mock=mock, temperature=0.6)
        try:
            data = extract_json(raw)
            items = [i for i in data.get("items", []) if i.get("platform") in platforms] or data.get("items", [])
            data["items"] = items[:MAX_ITEMS]
            plan = CampaignPlan.model_validate(data)
            for item in plan.items:
                item.day_offset = min(item.day_offset, days - 1)
            plan.items.sort(key=lambda i: (i.day_offset, i.time))
            return plan, prompt
        except (json.JSONDecodeError, ValidationError, AttributeError) as exc:
            last_error = str(exc)[:300]
            prompt += f"\n\nTa réponse précédente était invalide ({last_error}). Renvoie un JSON conforme."
    raise LLMError(f"Plan de campagne invalide : {last_error}")


def schedule_datetime(start: date, item: PlanItem) -> datetime:
    h, m = (int(x) for x in item.time.split(":"))
    day = start + timedelta(days=item.day_offset)
    return datetime(day.year, day.month, day.day, h, m)


class Trace:
    """Journal des appels d'outils de l'agent, renvoyé à l'interface."""

    def __init__(self) -> None:
        self.steps: list[dict] = []

    def log(self, tool: str, detail: str, ok: bool = True, started: float | None = None) -> None:
        step = {"tool": tool, "detail": detail, "ok": ok}
        if started is not None:
            step["ms"] = int((time.perf_counter() - started) * 1000)
        self.steps.append(step)
