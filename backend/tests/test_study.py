"""Étude utilisateurs : calculs (SUS, Spearman, gain de temps) et API."""
from app.models import Content
from app.study import spearman, summarize, sus_score


def test_score_sus_standard():
    assert sus_score([5, 1] * 5) == 100.0
    assert sus_score([1, 5] * 5) == 0.0
    assert sus_score([3] * 10) == 50.0
    assert sus_score([4, 2, 4, 2, 4, 2, 4, 2, 4, 2]) == 75.0
    assert sus_score([3] * 9) is None and sus_score([6] + [3] * 9) is None


def test_spearman_avec_ex_aequo():
    assert round(spearman([1, 2, 3, 4], [10, 20, 30, 40]), 6) == 1.0
    assert round(spearman([1, 2, 3, 4], [4, 3, 2, 1]), 6) == -1.0
    assert round(spearman([1, 2, 2, 3], [1, 2, 2, 3]), 6) == 1.0
    assert round(spearman([1, 2, 3, 4, 5], [2, 1, 4, 3, 5]), 6) == 0.8  # 1 - 6·4 / (5·24)
    assert spearman([1, 2], [1, 2]) is None


def test_synthese_et_objectifs():
    sessions = [
        {"time_without_s": 600, "time_with_s": 180, "sus": [5, 1] * 5,
         "ratings": [{"content_id": 1, "rating": 2}, {"content_id": 2, "rating": 4}, {"content_id": 3, "rating": 5}]},
        {"time_without_s": 400, "time_with_s": 200, "sus": [4, 2] * 5,
         "ratings": [{"content_id": 1, "rating": 1}, {"content_id": 2, "rating": 4}, {"content_id": 3, "rating": 4}]},
    ]
    s = summarize(sessions, {1: 6.0, 2: 8.0, 3: 9.5})
    assert s["sus"]["mean"] == 87.5
    assert s["time"]["mean_reduction"] == 0.6  # (0,7 + 0,5) / 2
    assert s["judge_correlation"]["spearman"] == 1.0 and s["judge_correlation"]["n_contents"] == 3
    assert s["quality"]["mean"] == 3.33
    assert s["objectives"]["sus"]["met"] and not s["objectives"]["quality"]["met"]
    empty = summarize([], {})
    assert empty["objectives"]["sus"]["met"] is None and empty["quality"]["mean"] is None


def test_api_etude_complete(client, auth, profile):
    from app.database import SessionLocal
    pid = profile["id"]
    with SessionLocal() as db:  # 10 contenus notés par le juge, de 5,0 à 9,5
        for i in range(10):
            db.add(Content(profile_id=pid, type="post", platform="instagram",
                           body={"hook": f"Accroche {i}", "text": "Texte", "cta": "Achetez", "hashtags": ["#a"],
                                 "image_prompt": "", "scenes": []}, quality_score=5 + i * 0.5))
        db.commit()
    setup = client.get(f"/study/setup?profile_id={pid}", headers=auth).json()
    assert len(setup["contents"]) == 8 and len(setup["sus_items"]) == 10 and setup["tool_first"] is False
    assert "Baoui Store" in setup["brief"] and "quality_score" not in setup["contents"][0]
    ids = [c["id"] for c in setup["contents"]]

    for k, tester in enumerate(["Amine", "Sara", "Youssef"]):
        r = client.post("/study/sessions", headers=auth, json={
            "profile_id": pid, "tester": tester, "tool_first": k % 2 == 1,
            "time_without_s": 500 + 50 * k, "time_with_s": 150, "text_without": "x", "text_with": "y",
            "ratings": [{"content_id": cid, "rating": min(5, 1 + j // 2)} for j, cid in enumerate(ids)],
            "sus": [4, 2] * 5, "comment": "Bien"})
        assert r.status_code == 201, r.text
        assert r.json()["sus_score"] == 75.0
    assert client.get(f"/study/setup?profile_id={pid}", headers=auth).json()["tool_first"] is True

    s = client.get(f"/study/summary?profile_id={pid}", headers=auth).json()
    assert s["n_sessions"] == 3 and s["sus"]["mean"] == 75.0 and s["objectives"]["sus"]["met"]
    assert s["judge_correlation"]["spearman"] > 0.9 and s["objectives"]["time_reduction"]["met"]
    md = client.get(f"/study/report.md?profile_id={pid}", headers=auth).text
    assert "Étude utilisateurs" in md and "| Satisfaction |" in md and "75.0 / 100" in md

    sessions = client.get(f"/study/sessions?profile_id={pid}", headers=auth).json()
    assert client.delete(f"/study/sessions/{sessions[0]['id']}", headers=auth).status_code == 204
    assert len(client.get(f"/study/sessions?profile_id={pid}", headers=auth).json()) == 2


def test_api_etude_refus(client, auth, other_auth, profile):
    pid = profile["id"]
    base = {"profile_id": pid, "tester": "Test"}
    assert client.post("/study/sessions", headers=auth, json={**base, "sus": [3] * 9}).status_code == 422
    r = client.post("/study/sessions", headers=auth, json={**base, "ratings": [{"content_id": 999, "rating": 3}]})
    assert r.status_code == 422
    assert client.get(f"/study/summary?profile_id={pid}", headers=other_auth).status_code == 404
    sid = client.post("/study/sessions", headers=auth, json=base).json()["id"]
    assert client.delete(f"/study/sessions/{sid}", headers=other_auth).status_code == 404
