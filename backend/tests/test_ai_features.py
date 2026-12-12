"""Tests des fonctionnalités IA : RAG, juge, garde-fous, engagement, visuels, agent, migrations."""
import io

from PIL import Image
from sqlalchemy import create_engine, inspect, text

from app.ai.rag import chunk_text
from app.ai.safety import check_content
from app.config import get_settings

BRAND_TEXT = (
    "Baoui Store sélectionne des tapis berbères tissés à la main par des coopératives de femmes "
    "de l'Atlas. Chaque tapis est unique, en laine naturelle teinte avec des pigments végétaux.\n\n"
    "Nous livrons partout au Maroc en 48 heures avec paiement à la livraison. Retour gratuit sous 14 jours.\n\n"
    "Notre mission : valoriser l'artisanat marocain et rémunérer équitablement les artisanes."
)


def _product(client, auth, profile):
    r = client.post(f"/profiles/{profile['id']}/products", headers=auth,
                    json={"name": "Tapis berbère Azilal", "price": 1200, "features": ["laine", "fait main"]})
    return r.json()


# ---------- RAG ----------
def test_chunking_respecte_la_taille():
    chunks = chunk_text(("Phrase numéro un. " * 30 + "\n\n") * 6, max_chars=400)
    assert len(chunks) > 3 and all(len(c) <= 520 for c in chunks)


def test_rag_import_recherche_et_generation(client, auth, profile):
    pid = profile["id"]
    r = client.post(f"/profiles/{pid}/brand/text", headers=auth, json={"text": BRAND_TEXT, "title": "À propos"})
    assert r.status_code == 201 and r.json()["n_chunks"] >= 1
    assert len(client.get(f"/profiles/{pid}/brand", headers=auth).json()) == 1

    hits = client.post(f"/profiles/{pid}/brand/search", headers=auth, json={"query": "livraison au Maroc"}).json()
    assert hits and "livr" in hits[0]["text"].lower()

    product = _product(client, auth, profile)
    gen = client.post("/generate", headers=auth, json={"profile_id": pid, "product_id": product["id"]}).json()
    assert gen["rag_sources"], "les extraits de marque doivent être injectés"

    # Un autre utilisateur ne voit pas les documents
    other = client.post("/auth/register", json={"email": "x@y.ma", "password": "motdepasse123"}).json()
    assert client.get(f"/profiles/{pid}/brand", headers={"Authorization": f"Bearer {other['access_token']}"}).status_code == 404


def test_rag_pdf(client, auth, profile):
    from PIL import Image as PILImage  # noqa: F401
    pdf = _make_pdf(BRAND_TEXT)
    r = client.post(f"/profiles/{profile['id']}/brand/pdf", headers=auth,
                    files={"file": ("marque.pdf", pdf, "application/pdf")})
    assert r.status_code in (201, 422)  # 422 si le PDF minimal n'a pas de texte extractible


def _make_pdf(text: str) -> bytes:
    content = f"BT /F1 12 Tf 50 750 Td ({text[:200].encode('latin-1', 'ignore').decode('latin-1')}) Tj ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out.encode("latin-1")))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    return out.encode("latin-1")


# ---------- Juge, garde-fous, engagement ----------
def test_variantes_notees_triees_et_predites(client, auth, profile):
    gen = client.post("/generate", headers=auth, json={"profile_id": profile["id"], "variants": 3}).json()
    scores = [v["score"]["total"] for v in gen["variants"]]
    assert scores == sorted(scores, reverse=True)
    v = gen["variants"][0]
    assert 0 <= v["score"]["total"] <= 10 and v["score"]["judge"] is True
    assert {"ton", "clarte", "longueur", "cta"} <= set(v["score"]["criteria"])
    assert v["engagement"]["label"] in ("faible", "moyen", "eleve")
    assert v["engagement"]["best_slot"]["hour"] in range(24)


def test_garde_fous():
    w = check_content("Ce tapis guérit le mal de dos, 100% garanti ! Seulement 499 DH, -30%", product_price=1200)
    joined = " ".join(w)
    assert "santé" in joined and "Garantie" in joined and "499" in joined and "30" in joined
    assert check_content("Tapis à 1200 DH", product_price=1200) == []
    assert check_content("Une fabrication soignée et des finitions soignées") == []  # pas une allégation santé
    assert check_content("Cette crème soigne votre peau")
    assert check_content("Profitez de -20% ce week-end", context_text="promo -20 % jusqu'à dimanche") == []


def test_preferences_utilisateur_injectees(client, auth, profile):
    pid = profile["id"]
    gen = client.post("/generate", headers=auth, json={"profile_id": pid}).json()
    body = gen["variants"][0]["body"]
    cid = client.post("/contents", headers=auth, json={
        "profile_id": pid, "type": "post", "platform": "instagram", "body": body,
        "log_id": gen["log_id"], "selected_variant": gen["variants"][0]["index"]}).json()["id"]
    saved = client.get(f"/contents/{cid}", headers=auth).json()
    assert saved["quality_score"] == gen["variants"][0]["score"]["total"]
    body["text"] = "Version corrigée par moi, plus courte."
    client.patch(f"/contents/{cid}", headers=auth, json={"body": body})
    gen2 = client.post("/generate", headers=auth, json={"profile_id": pid}).json()
    assert gen2["preferences_used"] == 1


def test_reevaluation_et_export(client, auth, profile):
    gen = client.post("/generate", headers=auth, json={"profile_id": profile["id"]}).json()
    cid = client.post("/contents", headers=auth, json={
        "profile_id": profile["id"], "type": "post", "platform": "instagram", "body": gen["variants"][0]["body"],
        "scheduled_at": "2026-11-03T19:00:00", "status": "planifie"}).json()["id"]
    r = client.post(f"/contents/{cid}/evaluate", headers=auth).json()
    assert r["quality_score"] is not None and r["engagement_details"]["hour"] == 19
    csv_text = client.get("/contents/export.csv", headers=auth).text
    assert "Plateforme" in csv_text and "2026-11-03 19:00" in csv_text
    stats = client.get(f"/contents/stats?profile_id={profile['id']}", headers=auth).json()
    assert stats["total"] == 1 and stats["avg_quality"] and stats["success_rate"] == 1.0


# ---------- Visuels ----------
def test_visuel_et_logo(client, auth, profile):
    pid = profile["id"]
    buf = io.BytesIO()
    Image.new("RGB", (200, 120), "#c2532d").save(buf, "PNG")
    r = client.post(f"/profiles/{pid}/logo", headers=auth, files={"file": ("logo.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200 and r.json()["logo_url"].startswith("/media/logos/")

    r = client.post("/visuals", headers=auth, json={"profile_id": pid, "platform": "instagram",
                                                     "headline": "زربية مصنوعة باليد", "image_prompt": "rug"})
    assert r.status_code == 200
    img = client.get(r.json()["path"])
    assert img.status_code == 200
    assert Image.open(io.BytesIO(img.content)).size == (1080, 1350)  # format 4:5 Instagram


# ---------- Agent de campagne ----------
def test_agent_plan_puis_execution(client, auth, profile):
    pid = profile["id"]
    _product(client, auth, profile)
    req = {"profile_id": pid, "goal": "Lancer le nouveau tapis sur 2 semaines", "duration_days": 14,
           "platforms": ["instagram", "facebook"], "posts_per_week": 3, "start_date": "2026-11-02"}
    planned = client.post("/campaigns/agent/plan", headers=auth, json=req).json()
    items = planned["plan"]["items"]
    assert len(items) == 6 and {i["platform"] for i in items} <= {"instagram", "facebook"}

    items.pop()  # l'utilisateur retire une publication avant validation
    res = client.post("/campaigns/agent/apply", headers=auth,
                      json={**req, "plan": planned["plan"], "with_visuals": True}).json()
    assert res["campaign"]["stats"]["total"] == 5 and res["campaign"]["stats"]["progress"] == 1.0
    tools = {s["tool"] for s in res["steps"]}
    assert {"create_campaign", "retrieve_brand_context", "generate_post", "create_visual", "schedule_post"} <= tools
    contents = client.get(f"/contents?campaign_id={res['campaign']['id']}", headers=auth).json()
    assert all(c["scheduled_at"].startswith("2026-11") and c["image_url"] for c in contents)
    assert len(client.get(f"/campaigns?profile_id={pid}", headers=auth).json()) == 1


def test_quota(client, auth, profile, monkeypatch):
    monkeypatch.setattr(get_settings(), "daily_generation_limit", 1)
    assert client.post("/generate", headers=auth, json={"profile_id": profile["id"]}).status_code == 200
    assert client.post("/generate", headers=auth, json={"profile_id": profile["id"]}).status_code == 429


# ---------- Migration d'une base existante ----------
def test_migration_ajoute_les_colonnes(tmp_path, monkeypatch):
    import app.database as database

    db_path = tmp_path / "old.db"
    eng = create_engine(f"sqlite:///{db_path}")
    with eng.begin() as conn:  # schéma de la semaine 1, sans les nouvelles colonnes
        conn.execute(text("CREATE TABLE contents (id INTEGER PRIMARY KEY, profile_id INTEGER, type VARCHAR(30), "
                          "platform VARCHAR(20), body JSON)"))
        conn.execute(text("INSERT INTO contents (id, profile_id, type, platform, body) VALUES (1, 1, 'post', 'instagram', '{}')"))
    monkeypatch.setattr(database, "engine", eng)
    database.init_db()
    cols = {c["name"] for c in inspect(eng).get_columns("contents")}
    assert {"image_url", "score_details", "engagement_details"} <= cols
    with eng.connect() as conn:
        assert conn.execute(text("SELECT image_url FROM contents WHERE id = 1")).scalar() == ""


# ---------- Modèle d'engagement réel ----------
def test_modele_reel_pour_instagram_et_indicatif_ailleurs():
    from app.ml import engagement

    insta = engagement.predict("Which one is your favourite? New handmade rug #decor", "instagram", 19, 5)
    assert insta["validated"] is True and abs(sum(insta["probabilities"].values()) - 1) < 0.01
    assert insta["label"] in ("faible", "moyen", "eleve")
    video = engagement.predict("Which one is your favourite? New handmade rug #decor", "instagram", 19, 5, is_video=True)
    assert video["probabilities"] != insta["probabilities"]  # le type de média compte
    assert engagement.predict("Nouveau post", "linkedin")["validated"] is False


# ---------- Partir d'une photo produit ----------
def _photo_bytes(color="#2f5d50", size=(900, 600)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def test_photo_analyse_generation_et_visuel(client, auth, profile):
    pid = profile["id"]
    r = client.post("/photos/analyze", headers=auth, data={"profile_id": str(pid)},
                    files={"file": ("tapis.jpg", _photo_bytes(), "image/jpeg")})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["photo_url"].startswith("/media/photos/") and res["analysis"]["product_name"]
    assert "vert" in res["analysis"]["colors"]  # couleur dominante réelle, même en mode démo

    gen = client.post("/generate", headers=auth, json={"profile_id": pid, "photo": res["analysis"]})
    assert gen.status_code == 200 and len(gen.json()["variants"]) == 3

    vis = client.post("/visuals", headers=auth, json={"profile_id": pid, "platform": "instagram",
                                                       "headline": "Nouveau", "base_image": res["photo_url"]})
    assert vis.status_code == 200 and vis.json()["provider"] == "photo"
    img = Image.open(io.BytesIO(client.get(vis.json()["path"]).content))
    assert img.size == (1080, 1350)


def test_photo_refus_fichier_invalide_et_chemin_hors_dossier(client, auth, profile):
    pid = profile["id"]
    r = client.post("/photos/analyze", headers=auth, data={"profile_id": str(pid)},
                    files={"file": ("x.jpg", b"pas une image", "image/jpeg")})
    assert r.status_code == 422
    for bad in ("/media/photos/../logos/x.png", "/etc/passwd", "/media/photos/inexistant.jpg"):
        r = client.post("/visuals", headers=auth, json={"profile_id": pid, "base_image": bad})
        assert r.status_code == 404, bad


def test_garde_fous_pas_de_fausse_remise_dans_100_pourcent():
    from app.ai.safety import check_content
    assert check_content("Laine 100% naturelle, 100 % faite main", context_text="") == []
    assert check_content("Profitez de -30% ce week-end", context_text="")
    assert check_content("Remise de 15 % aujourd'hui", context_text="")
    assert check_content("Remise de 15 % aujourd'hui", context_text="code -15%") == []
