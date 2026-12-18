"""Juges indépendants, autocorrection guidée par le juge, guides de ton et préférences apprises."""
import json

import pytest

from app.ai.judge import evaluate
from app.ai.llm import LLMError, LLMProvider, describe, get_judge_providers
from app.ai.platforms import MarketingContent
from app.ai.prompts import GenerationContext, build_user_prompt
from app.ai.refine import needs_refine
from app.config import Settings, get_settings
from app.services import _refine_weak_variants


def _ctx(**kw):
    base = dict(brand_name="Dar Argan", sector="Cosmétique", description="Huile d'argan bio", values="",
                location="Marrakech", tone="amical", platform="instagram", content_type="post",
                objective="vente", language="fr")
    base.update(kw)
    return GenerationContext(**base)


def _content(text: str) -> MarketingContent:
    return MarketingContent.model_validate({
        "hook": "Le secret des femmes de Tamanar ✨", "text": text, "cta": "Commandez en DM",
        "hashtags": ["#argan", "#bio", "#maroc", "#beaute", "#naturel", "#madeinmorocco"],
        "image_prompt": "argan oil bottle", "scenes": []})


class FakeJudge(LLMProvider):
    """Note le ton selon le texte : 9 si le texte contient AMELIORE, sinon `base`."""
    name = "fake"

    def __init__(self, model: str, base: float = 5.0, broken: bool = False):
        super().__init__(get_settings())
        self.model, self.base, self.broken = model, base, broken

    def complete_json(self, system, user, mock=None, temperature=None):
        if self.broken:
            raise LLMError("juge indisponible")
        variants = [line for line in user.splitlines() if line.startswith("[")]
        evals = []
        for i, line in enumerate(variants):
            ton = 9.0 if "AMELIORE" in line else self.base
            evals.append({"index": i, "ton": ton, "clarte": 8, "pertinence_cible": 8, "coherence_marque": 8,
                          "suggestion": "Adoptez un ton plus chaleureux."})
        return json.dumps({"evaluations": evals})


class FakeWriter(LLMProvider):
    name = "writer"

    def __init__(self, text: str):
        super().__init__(get_settings())
        self.text, self.prompts = text, []

    def complete_json(self, system, user, mock=None, temperature=None):
        self.prompts.append(user)
        return json.dumps({"variants": [_content(self.text).model_dump()]}, ensure_ascii=False)


def test_configuration_des_juges():
    s = Settings(llm_provider="gemini", judge_models="gemini-3.5-flash, openai:gpt-4o-mini")
    assert [describe(p) for p in get_judge_providers(s)] == ["gemini:gemini-3.5-flash", "openai:gpt-4o-mini"]
    assert [describe(p) for p in get_judge_providers(Settings(llm_provider="mock"))] == ["mock:mock-v1"]


def test_juges_multiples_moyenne_desaccord_et_panne():
    contents = [_content("Une huile pressée à froid pour nourrir peau et cheveux.")]
    judges = [FakeJudge("a", base=8.0), FakeJudge("b", base=4.0), FakeJudge("c", broken=True)]
    (ev,), _ = evaluate(judges, _ctx(), contents)
    assert ev["criteria"]["ton"]["score"] == 6.0  # moyenne de 8 et 4, le juge en panne est ignoré
    assert ev["judges"] == ["fake:a", "fake:b"] and ev["judge_spread"] == 1.0
    (solo,), _ = evaluate(None, _ctx(), contents)
    assert solo["judge"] is False and solo["judges"] == []


def test_autocorrection_garde_seulement_une_version_meilleure():
    judge = FakeJudge("juge", base=5.0)
    ctx = _ctx()
    contents = [_content("Texte au ton froid et administratif.")]
    warnings = [[]]
    evaluations, _ = evaluate([judge], ctx, contents)
    assert needs_refine(evaluations[0], 7.0)

    writer = FakeWriter("AMELIORE : une huile qui prend soin de vous, pressée à froid.")
    _refine_weak_variants(writer, [judge], ctx, contents, warnings, evaluations)
    assert "AMELIORE" in contents[0].text
    assert evaluations[0]["refined"]["after"] > evaluations[0]["refined"]["before"]
    assert "Critique du directeur de création" in writer.prompts[0] and "Texte au ton froid" in writer.prompts[0]

    contents = [_content("Texte au ton froid et administratif.")]
    evaluations, _ = evaluate([judge], ctx, contents)
    _refine_weak_variants(FakeWriter("Toujours aussi froid."), [judge], ctx, contents, [[]], evaluations)
    assert "Texte au ton froid" in contents[0].text and "refined" not in evaluations[0]


def test_prompt_guides_de_ton_tiktok_et_preferences():
    prompt = build_user_prompt(_ctx(platform="tiktok", tone="luxe",
                                    learned_preferences=["Préfère des textes plus courts (environ 40 % de moins)."]))
    for expected in ["Respect du ton", "À éviter", "8 mots maximum", "Préférences apprises",
                     "40 % de moins"]:
        assert expected in prompt


def _generate_and_edit(client, auth, pid, new_text):
    gen = client.post("/generate", headers=auth, json={"profile_id": pid}).json()
    chosen = gen["variants"][0]
    cid = client.post("/contents", headers=auth, json={
        "profile_id": pid, "type": "post", "platform": "instagram", "body": chosen["body"],
        "log_id": gen["log_id"], "selected_variant": chosen["index"]}).json()["id"]
    body = dict(chosen["body"], text=new_text, hashtags=chosen["body"]["hashtags"][:2])
    assert client.patch(f"/contents/{cid}", headers=auth, json={"body": body}).status_code == 200


def test_preferences_apprises_des_retouches(client, auth, other_auth, profile):
    pid = profile["id"]
    empty = client.get(f"/profiles/{pid}/preferences", headers=auth).json()
    assert empty["rules"] == [] and empty["n_edits"] == 0

    for _ in range(3):
        _generate_and_edit(client, auth, pid, "Court et efficace.")
    learned = client.get(f"/profiles/{pid}/preferences", headers=auth).json()
    assert learned["n_edits"] == 3 and learned["n_choices"] == 3
    assert any("plus courts" in r for r in learned["rules"])
    assert any("moins de hashtags" in r for r in learned["rules"])
    assert client.get(f"/profiles/{pid}/preferences", headers=other_auth).status_code == 404

    from app.database import SessionLocal
    from app.models import GenerationLog
    client.post("/generate", headers=auth, json={"profile_id": pid})
    with SessionLocal() as db:
        last = db.query(GenerationLog).order_by(GenerationLog.id.desc()).first()
        assert "Préférences apprises" in last.prompt and "plus courts" in last.prompt
