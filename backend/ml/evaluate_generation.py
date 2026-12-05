"""Évalue la qualité de la génération avec le fournisseur LLM configuré dans .env.

Produit les indicateurs du cahier des charges (§8.5) :
- taux de sorties JSON valides du premier coup, taux de succès global
- score moyen du juge (global et par critère), par plateforme et par langue
- latence moyenne
- effet du RAG : cohérence de marque avec / sans extraits de marque
- part des contenus signalés par les garde-fous

Usage : python ml/evaluate_generation.py [--n 2]   (n = répétitions par combinaison)
Résultat : ml/reports/generation_report.md
"""
import argparse
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/eval.db")

from app.ai.generator import generate  # noqa: E402
from app.ai.judge import evaluate  # noqa: E402
from app.ai.llm import LLMError, get_provider  # noqa: E402
from app.ai.platforms import MarketingContent  # noqa: E402
from app.ai.prompts import GenerationContext  # noqa: E402
from app.ai.rag import chunk_text  # noqa: E402
from app.ai.safety import check_content  # noqa: E402

BRAND = dict(brand_name="Baoui Store", sector="Décoration artisanale",
             description="Boutique en ligne de tapis berbères et d'objets de décoration faits main au Maroc.",
             values="Artisanat, commerce équitable, authenticité", location="Marrakech", tone="amical")
PRODUCT = {"name": "Tapis berbère Azilal", "price": 1200, "currency": "MAD",
           "description": "Tapis tissé à la main dans l'Atlas", "features": ["laine naturelle", "pièce unique", "200 x 150 cm"]}
AUDIENCE = {"age_range": "25-45", "interests": ["décoration", "artisanat"], "region": "Maroc"}
BRAND_DOC = ("Chez Baoui Store, chaque tapis raconte l'histoire d'une artisane de l'Atlas. Nous travaillons "
             "directement avec trois coopératives de femmes à Azilal et Boujad. Livraison offerte partout au "
             "Maroc, paiement à la livraison, retour gratuit sous 14 jours. On vous tutoie, on parle simplement, "
             "avec chaleur, sans jargon.")
PLATFORMS = ["instagram", "facebook", "linkedin", "tiktok"]
LANGUAGES = ["fr", "darija", "ar"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=1, help="répétitions par combinaison")
    args = parser.parse_args()
    provider = get_provider()
    print(f"Fournisseur : {provider.name} ({provider.model})")
    rows = []
    for platform in PLATFORMS:
        for language in LANGUAGES:
            for use_rag in (True, False):
                for _ in range(args.n):
                    ctx = GenerationContext(**BRAND, platform=platform, content_type="post", objective="vente",
                                            language=language, variants=2, product=PRODUCT, audience=AUDIENCE,
                                            brand_examples=chunk_text(BRAND_DOC) if use_rag else [])
                    t0 = time.perf_counter()
                    try:
                        res = generate(provider, ctx)
                    except LLMError as exc:
                        rows.append({"platform": platform, "language": language, "rag": use_rag, "ok": False,
                                     "error": str(exc)})
                        continue
                    latency = time.perf_counter() - t0
                    contents = [v.content for v in res.variants]
                    evals, _ = evaluate(provider, ctx, contents)
                    for c, ev in zip(contents, evals):
                        rows.append({
                            "platform": platform, "language": language, "rag": use_rag, "ok": True,
                            "first_try": res.attempts == 1, "latency": latency, "score": ev["total"],
                            "criteria": {k: v["score"] for k, v in ev["criteria"].items()},
                            "flagged": bool(check_content(c.full_text(), product_price=PRODUCT["price"],
                                                          context_text=BRAND_DOC)),
                        })
                    print(f"  {platform:9s} {language:7s} rag={use_rag!s:5s} → {[e['total'] for e in evals]}")

    ok = [r for r in rows if r["ok"]]
    calls = len({(r["platform"], r["language"], r["rag"], id(r)) for r in rows})
    mean = lambda xs: round(statistics.mean(xs), 2) if xs else None  # noqa: E731
    by = defaultdict(list)
    for r in ok:
        by[("plateforme", r["platform"])].append(r["score"])
        by[("langue", r["language"])].append(r["score"])
    crit = defaultdict(list)
    for r in ok:
        for k, v in r["criteria"].items():
            crit[k].append(v)
    rag_on = [r["criteria"].get("coherence_marque") for r in ok if r["rag"] and "coherence_marque" in r["criteria"]]
    rag_off = [r["criteria"].get("coherence_marque") for r in ok if not r["rag"] and "coherence_marque" in r["criteria"]]

    report = [
        "# Rapport — évaluation de la génération", "",
        f"- Fournisseur : **{provider.name}** (`{provider.model}`)",
        f"- Contenus évalués : {len(ok)} (échecs : {len(rows) - len(ok)})",
        f"- Sorties JSON valides du premier coup : **{mean([float(r['first_try']) for r in ok]) * 100 if ok else 0:.0f} %**",
        f"- Score moyen du juge : **{mean([r['score'] for r in ok])} / 10**",
        f"- Latence moyenne d'une génération (2 variantes) : {mean([r['latency'] for r in ok])} s",
        f"- Contenus signalés par les garde-fous : {mean([float(r['flagged']) for r in ok]) * 100 if ok else 0:.0f} %",
        "", "## Effet du RAG sur la cohérence de marque", "",
        "| Configuration | Cohérence de marque (moyenne /10) |", "| --- | --- |",
        f"| Avec extraits de marque | {mean(rag_on)} |", f"| Sans extraits de marque | {mean(rag_off)} |",
        "", "## Score par critère", "", "| Critère | Moyenne /10 |", "| --- | --- |",
        *[f"| {k} | {mean(v)} |" for k, v in crit.items()],
        "", "## Score par plateforme et par langue", "", "| Groupe | Moyenne /10 |", "| --- | --- |",
        *[f"| {g} : {k} | {mean(v)} |" for (g, k), v in sorted(by.items())],
    ]
    out = Path(__file__).parent / "reports" / "generation_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"\nRapport → {out}")


if __name__ == "__main__":
    main()
