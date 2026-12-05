import json

import pytest

from app.ai.generator import extract_json, generate, parse_variants
from app.ai.llm import LLMProvider, MockProvider
from app.ai.platforms import MarketingContent, check_constraints
from app.ai.prompts import GenerationContext, build_user_prompt
from app.config import get_settings


# ---------- Authentification ----------
def test_register_login_me(client):
    r = client.post("/auth/register", json={"email": "A@x.com", "password": "motdepasse123"})
    assert r.status_code == 201
    assert client.post("/auth/register", json={"email": "a@x.com", "password": "motdepasse123"}).status_code == 409
    assert client.post("/auth/login", json={"email": "a@x.com", "password": "mauvais!!"}).status_code == 401
    token = client.post("/auth/login", json={"email": "a@x.com", "password": "motdepasse123"}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "a@x.com"


def test_routes_protegees(client):
    assert client.get("/profiles").status_code == 401
    assert client.get("/profiles", headers={"Authorization": "Bearer faux"}).status_code == 401


def test_mot_de_passe_trop_court(client):
    assert client.post("/auth/register", json={"email": "b@x.com", "password": "court"}).status_code == 422


# ---------- Profils, produits, cibles ----------
def test_profil_crud_et_isolation(client, auth, other_auth, profile):
    pid = profile["id"]
    r = client.patch(f"/profiles/{pid}", headers=auth, json={"tone": "luxe"})
    assert r.status_code == 200 and r.json()["tone"] == "luxe"

    r = client.post(f"/profiles/{pid}/products", headers=auth,
                    json={"name": "Tapis berbère", "price": 1200, "features": ["laine", "fait main"]})
    assert r.status_code == 201
    r = client.post(f"/profiles/{pid}/audiences", headers=auth,
                    json={"age_range": "25-40", "interests": ["déco"], "region": "Maroc"})
    assert r.status_code == 201

    full = client.get(f"/profiles/{pid}", headers=auth).json()
    assert len(full["products"]) == 1 and len(full["audiences"]) == 1

    # Un autre utilisateur ne voit ni ne modifie ce profil
    assert client.get(f"/profiles/{pid}", headers=other_auth).status_code == 404
    assert client.patch(f"/profiles/{pid}", headers=other_auth, json={"name": "x"}).status_code == 404
    assert client.get("/profiles", headers=other_auth).json() == []

    assert client.delete(f"/profiles/{pid}", headers=auth).status_code == 204
    assert client.get(f"/profiles/{pid}", headers=auth).status_code == 404


# ---------- Génération ----------
@pytest.mark.parametrize("platform", ["instagram", "facebook", "linkedin", "tiktok"])
@pytest.mark.parametrize("language", ["fr", "darija", "darija_latin"])
def test_generation_par_plateforme(client, auth, profile, platform, language):
    r = client.post("/generate", headers=auth, json={
        "profile_id": profile["id"], "platform": platform, "language": language, "variants": 3,
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["provider"] == "mock" and len(data["variants"]) == 3
    for v in data["variants"]:
        content = MarketingContent.model_validate(v["body"])
        errors, _ = check_constraints(content, platform, "post")
        assert errors == []


def test_generation_script_contient_des_scenes(client, auth, profile):
    r = client.post("/generate", headers=auth, json={
        "profile_id": profile["id"], "content_type": "script", "platform": "tiktok",
    })
    assert r.status_code == 200
    assert all(v["body"]["scenes"] for v in r.json()["variants"])


def test_generation_profil_d_un_autre(client, other_auth, profile):
    r = client.post("/generate", headers=other_auth, json={"profile_id": profile["id"]})
    assert r.status_code == 404


# ---------- Contenus ----------
def test_sauvegarde_edition_versions_planification(client, auth, profile):
    gen = client.post("/generate", headers=auth, json={"profile_id": profile["id"]}).json()
    body = gen["variants"][1]["body"]
    r = client.post("/contents", headers=auth, json={
        "profile_id": profile["id"], "type": "post", "platform": "instagram", "body": body,
        "log_id": gen["log_id"], "selected_variant": 1,
    })
    assert r.status_code == 201
    cid = r.json()["id"]

    body["text"] = "Texte modifié par l'utilisateur"
    r = client.patch(f"/contents/{cid}", headers=auth, json={"body": body})
    assert r.json()["body"]["text"] == "Texte modifié par l'utilisateur"
    versions = client.get(f"/contents/{cid}/versions", headers=auth).json()
    assert [v["source"] for v in versions] == ["ia", "utilisateur"]

    assert client.patch(f"/contents/{cid}", headers=auth, json={"status": "planifie"}).status_code == 422
    r = client.patch(f"/contents/{cid}", headers=auth, json={"scheduled_at": "2026-11-02T10:00:00Z"})
    assert r.json()["status"] == "planifie"

    regen = client.post(f"/contents/{cid}/regenerate", headers=auth, json={"instruction": "plus court"})
    assert regen.status_code == 200 and len(regen.json()["variants"]) == 2

    stats = client.get("/contents/stats", headers=auth).json()
    assert stats["total"] == 1 and stats["by_status"] == {"planifie": 1} and stats["generations"] == 2


def test_contenu_isole(client, auth, other_auth, profile):
    gen = client.post("/generate", headers=auth, json={"profile_id": profile["id"]}).json()
    cid = client.post("/contents", headers=auth, json={
        "profile_id": profile["id"], "type": "post", "platform": "instagram", "body": gen["variants"][0]["body"],
    }).json()["id"]
    assert client.get(f"/contents/{cid}", headers=other_auth).status_code == 404
    assert client.get("/contents", headers=other_auth).json() == []


# ---------- Logique IA (sans API) ----------
def _ctx(**kw):
    base = dict(brand_name="Baoui", sector="Déco", description="", values="", location="Marrakech",
                tone="amical", platform="instagram", content_type="post", objective="vente", language="darija")
    base.update(kw)
    return GenerationContext(**base)


def test_prompt_contient_les_blocs():
    prompt = build_user_prompt(_ctx(product={"name": "Tapis", "price": 1200, "features": ["laine"]}))
    for expected in ["Baoui", "Tapis", "1200 MAD", "Instagram", "darija", "variants"]:
        assert expected in prompt


def test_extract_json_tolere_les_blocs_markdown():
    assert extract_json('Voici :\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('blabla {"a": 2} fin') == {"a": 2}


def test_parse_variants_rejette_les_sorties_invalides():
    raw = json.dumps({"variants": [{"hook": "x", "text": ""}, {"hook": "ok", "text": "Bonjour", "hashtags": [f"tag{i}" for i in range(30)]}]})
    valid, problems = parse_variants(raw, "facebook", "post")
    assert valid == [] and len(problems) == 2


def test_hashtags_normalises():
    c = MarketingContent(hook="h", text="t", hashtags=["maroc", "#Maroc", " deco "])
    assert c.hashtags == ["#maroc", "#deco"]


class FlakyProvider(LLMProvider):
    """Renvoie d'abord du JSON cassé, puis une sortie valide : teste la régénération automatique."""
    name = "flaky"

    def __init__(self):
        super().__init__(get_settings())
        self.calls = 0

    def complete_json(self, system, user, mock=None, temperature=None):
        self.calls += 1
        if self.calls == 1:
            return "désolé, voici {pas du json"
        assert "Correction demandée" in user
        return MockProvider(get_settings()).complete_json(system, user, mock)


def test_regeneration_automatique_si_json_invalide():
    provider = FlakyProvider()
    result = generate(provider, _ctx(variants=2))
    assert provider.calls == 2 and result.attempts == 2 and len(result.variants) == 2
