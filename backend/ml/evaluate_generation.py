"""Évalue la qualité de la génération avec le fournisseur LLM configuré dans .env.

Produit les indicateurs du cahier des charges (§8.5) :
- taux de sorties JSON valides du premier coup, taux de succès global
- score moyen du juge (global et par critère), par plateforme et par langue
- latence moyenne
- effet du RAG : cohérence de marque avec / sans extraits de marque
- part des contenus signalés par les garde-fous

Usage : python ml/evaluate_generation.py [--n 2] [--pause 4] [--retries 2] [--retry-wait 60] [--refine | --no-refine]
  n = répétitions par combinaison, pause = secondes entre deux appels (quota gratuit Gemini)
  retries = nouveaux passages sur les combinaisons en échec (503 surcharge), après retry-wait secondes
Résultat : ml/reports/generation_report.md
"""
import argparse
import re
import statistics
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/eval.db")

from app.ai.generator import generate  # noqa: E402
from app.ai.judge import evaluate  # noqa: E402
from app.ai.llm import LLMError, describe, get_judge_providers, get_provider  # noqa: E402
from app.ai.platforms import MarketingContent  # noqa: E402
from app.ai.prompts import GenerationContext  # noqa: E402
from app.ai.rag import chunk_text  # noqa: E402
from app.ai.safety import check_content  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.services import _refine_weak_variants  # noqa: E402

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
# Tout ce que l'utilisateur a fourni, comme dans l'application (services._context_text) :
# un prix ou une remise présents ici ne sont pas considérés comme inventés.
CONTEXT_TEXT = " ".join([BRAND_DOC, BRAND["description"], PRODUCT["description"], *PRODUCT["features"],
                         f"{PRODUCT['price']} {PRODUCT['currency']}"])


def _short_error(message: str) -> str:
    """Résume une erreur fournisseur (code HTTP + début du message)."""
    m = re.search(r"répondu (\d{3})", message)
    if m:
        code = m.group(1)
        label = {"429": "quota par minute dépassé", "503": "service surchargé", "504": "délai dépassé"}.get(code, "")
        return f"HTTP {code} {label}".strip()
    return message[:100]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=1, help="répétitions par combinaison")
    parser.add_argument("--pause", type=float, default=4.0, help="secondes de pause entre deux combinaisons")
    parser.add_argument("--retries", type=int, default=2, help="nouveaux passages sur les combinaisons en échec")
    parser.add_argument("--retry-wait", type=float, default=60.0, help="secondes d'attente avant chaque nouveau passage")
    parser.add_argument("--refine", action="store_true", help="force l'autocorrection (mode qualité)")
    parser.add_argument("--no-refine", action="store_true", help="désactive l'autocorrection (comparaison avant/après)")
    args = parser.parse_args()
    provider = get_provider()
    judges = get_judge_providers()
    refine_on = (args.refine or get_settings().refine_enabled) and not args.no_refine
    judge_names = ", ".join(describe(j) for j in judges)
    print(f"Fournisseur : {provider.name} ({provider.model}) · juge(s) : {judge_names} · "
          f"autocorrection : {'oui' if refine_on else 'non'}")
    rows = []

    def run_combo(platform: str, language: str, use_rag: bool) -> bool:
        """Génère et évalue une combinaison ; renvoie False si le fournisseur a échoué."""
        ctx = GenerationContext(**BRAND, platform=platform, content_type="post", objective="vente",
                                language=language, variants=2, product=PRODUCT, audience=AUDIENCE,
                                brand_examples=chunk_text(BRAND_DOC) if use_rag else [])
        t0 = time.perf_counter()
        try:
            res = generate(provider, ctx)
            contents = [v.content for v in res.variants]
            evals, _ = evaluate(judges, ctx, contents)
            if refine_on:
                _refine_weak_variants(provider, judges, ctx, contents, [v.warnings for v in res.variants], evals)
            latency = time.perf_counter() - t0
        except LLMError as exc:
            print(f"  {platform:9s} {language:7s} rag={use_rag!s:5s} → ÉCHEC : {str(exc)[:120]}")
            failed.append({"platform": platform, "language": language, "rag": use_rag, "error": str(exc)})
            return False
        for c, ev in zip(contents, evals):
            flags = check_content(c.full_text(), product_price=PRODUCT["price"], context_text=CONTEXT_TEXT)
            rows.append({
                "platform": platform, "language": language, "rag": use_rag, "ok": True,
                "first_try": res.attempts == 1, "latency": latency, "score": ev["total"],
                "criteria": {k: v["score"] for k, v in ev["criteria"].items()},
                "flagged": bool(flags), "flags": flags,
                "refined": ev.get("refined"), "spread": ev.get("judge_spread"),
            })
        print(f"  {platform:9s} {language:7s} rag={use_rag!s:5s} → {[e['total'] for e in evals]}")
        return True

    todo = [(p, lang, rag) for p in PLATFORMS for lang in LANGUAGES for rag in (True, False) for _ in range(args.n)]
    failed: list[dict] = []
    for k in range(args.retries + 1):
        if k:
            print(f"\nNouvel essai de {len(todo)} combinaison(s) en échec dans {args.retry_wait:.0f} s…")
            time.sleep(args.retry_wait)
        failed = []
        for i, combo in enumerate(todo):
            if i:
                time.sleep(args.pause)
            run_combo(*combo)
        todo = [(f["platform"], f["language"], f["rag"]) for f in failed]
        if not todo:
            break
    rows += [{**f, "ok": False} for f in failed]   # échecs définitifs uniquement

    ok = [r for r in rows if r["ok"]]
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
    # Comparaison appariée : seulement les (plateforme, langue) réussies avec ET sans RAG
    done = {(r["platform"], r["language"], r["rag"]) for r in ok}
    paired = {(p, lang) for p, lang, _ in done if (p, lang, True) in done and (p, lang, False) in done}
    rag_on_p = [r["criteria"]["coherence_marque"] for r in ok
                if r["rag"] and (r["platform"], r["language"]) in paired and "coherence_marque" in r["criteria"]]
    rag_off_p = [r["criteria"]["coherence_marque"] for r in ok
                 if not r["rag"] and (r["platform"], r["language"]) in paired and "coherence_marque" in r["criteria"]]

    refined = [r["refined"] for r in ok if r.get("refined")]
    gains = [x["after"] - x["before"] for x in refined]
    spreads = [r["spread"] for r in ok if r.get("spread") is not None]
    failures = Counter(_short_error(r["error"]) for r in rows if not r["ok"])
    flag_kinds = Counter(f.split(" «")[0].split(" à vérifier")[0] for r in ok for f in r["flags"])
    flag_examples = [f for r in ok for f in r["flags"]][:8]
    report = [
        "# Rapport — évaluation de la génération", "",
        f"- Fournisseur : **{provider.name}** (`{provider.model}`)",
        f"- Juge(s) : {judge_names}" + (" — **indépendant(s) du générateur**"
                                         if all(describe(j) != describe(provider) for j in judges) else ""),
        f"- Autocorrection guidée par le juge : {'activée' if refine_on else 'désactivée'}"
        + (f" — {len(refined)} variante(s) réécrite(s), gain moyen +{mean(gains)} point(s)" if refined else ""),
        *([f"- Écart moyen entre juges : {mean(spreads)} point(s)"] if spreads else []),
        f"- Contenus évalués : {len(ok)} (échecs : {len(rows) - len(ok)})",
        f"- Sorties JSON valides du premier coup : **{mean([float(r['first_try']) for r in ok]) * 100 if ok else 0:.0f} %**",
        f"- Score moyen du juge : **{mean([r['score'] for r in ok])} / 10**",
        f"- Latence d'une génération (2 variantes) : moyenne {mean([r['latency'] for r in ok])} s, "
        f"médiane {round(statistics.median([r['latency'] for r in ok]), 2) if ok else None} s",
        f"- Contenus signalés par les garde-fous : {mean([float(r['flagged']) for r in ok]) * 100 if ok else 0:.0f} %",
        "", "## Échecs", "",
        *([f"- {n} × {msg}" for msg, n in failures.most_common()] or ["- Aucun"]),
        "", "## Garde-fous : motifs des signalements", "",
        *([f"- {n} × {kind}" for kind, n in flag_kinds.most_common()] or ["- Aucun"]),
        "", "Exemples :", "", *[f"- {f}" for f in flag_examples],
        "", "## Effet du RAG sur la cohérence de marque", "",
        "| Configuration | Cohérence de marque (moyenne /10) |", "| --- | --- |",
        f"| Avec extraits de marque | {mean(rag_on)} |", f"| Sans extraits de marque | {mean(rag_off)} |",
        "", f"Comparaison appariée ({len(paired)} couples plateforme × langue réussis dans les deux configurations) : "
        f"avec {mean(rag_on_p)} / sans {mean(rag_off_p)}.",
        "", "## Score par critère", "", "| Critère | Moyenne /10 |", "| --- | --- |",
        *[f"| {k} | {mean(v)} |" for k, v in crit.items()],
        "", "## Score par plateforme et par langue", "", "| Groupe | Moyenne /10 |", "| --- | --- |",
        *[f"| {g} : {k} | {mean(v)} |" for (g, k), v in sorted(by.items())],
        "", "## Limites", "",
        (f"- Le juge utilise le même modèle que le générateur ({provider.model}) : risque d'auto-complaisance, "
         "les scores absolus sont probablement optimistes. Les comparaisons (RAG, langues, plateformes) restent valables."
         if any(describe(j) == describe(provider) for j in judges) else
         f"- Juge(s) différent(s) du générateur ({judge_names}) : l'auto-complaisance est limitée, mais un LLM "
         "reste un juge imparfait ; la corrélation avec les notes humaines (étude utilisateurs) le vérifie."),
        "- Les critères hashtags, CTA, accroche et longueur sont vérifiés par des règles : 10/10 signifie "
        "« format respecté », pas « contenu excellent ».",
        f"- Échantillon réduit ({len(ok)} contenus) : un écart de moins de 0,5 point n'est pas significatif.",
    ]
    out = Path(__file__).parent / "reports" / "generation_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"\nRapport → {out}")


if __name__ == "__main__":
    main()
