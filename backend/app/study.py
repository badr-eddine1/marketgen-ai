"""Étude utilisateurs : calcul des critères de réussite 8.5 du cahier des charges.

- Qualité perçue : note moyenne des testeurs (1 à 5), objectif ≥ 4
- Fiabilité du juge : corrélation de Spearman entre le score du juge (/10) et la note humaine
  moyenne de chaque contenu, objectif ≥ 0,6
- Gain de temps : réduction du temps de rédaction d'un post avec l'outil, objectif ≥ 60 %
- Satisfaction : score SUS (System Usability Scale, 0 à 100), objectif ≥ 70
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict

SUS_ITEMS = [
    "Je pense que j'aimerais utiliser cet outil fréquemment.",
    "J'ai trouvé cet outil inutilement complexe.",
    "J'ai trouvé cet outil facile à utiliser.",
    "Je pense que j'aurais besoin de l'aide d'une personne technique pour utiliser cet outil.",
    "J'ai trouvé que les différentes fonctions de cet outil étaient bien intégrées.",
    "J'ai trouvé qu'il y avait trop d'incohérences dans cet outil.",
    "J'imagine que la plupart des gens apprendraient très vite à utiliser cet outil.",
    "J'ai trouvé cet outil très lourd à utiliser.",
    "Je me suis senti·e très en confiance en utilisant cet outil.",
    "J'ai dû apprendre beaucoup de choses avant de pouvoir utiliser cet outil.",
]

OBJECTIVES = {
    "quality": 4.0,
    "judge_correlation": 0.6,
    "time_reduction": 0.6,
    "sus": 70.0,
}


def sus_score(answers: list[int]) -> float | None:
    """Score SUS standard : items impairs (x - 1), items pairs (5 - x), somme × 2,5."""
    if len(answers) != 10 or any(not 1 <= a <= 5 for a in answers):
        return None
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1  # rang moyen pour les ex aequo
        i = j + 1
    return ranks


def pearson(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3:
        return None
    mx, my = statistics.fmean(x), statistics.fmean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def spearman(x: list[float], y: list[float]) -> float | None:
    return pearson(_ranks(x), _ranks(y)) if len(x) >= 3 else None


def _r(v: float | None, nd: int = 2) -> float | None:
    return None if v is None else round(v, nd)


def summarize(sessions: list[dict], judge_scores: dict[int, float]) -> dict:
    """`sessions` : dicts avec time_without_s, time_with_s, ratings, sus ; `judge_scores` : id → score /10."""
    sus = [s for s in (sus_score(x.get("sus") or []) for x in sessions) if s is not None]
    all_ratings = [r["rating"] for x in sessions for r in x.get("ratings") or []]

    timed = [x for x in sessions if x.get("time_without_s") and x.get("time_with_s")]
    reductions = [1 - x["time_with_s"] / x["time_without_s"] for x in timed]
    t_without = [x["time_without_s"] for x in timed]
    t_with = [x["time_with_s"] for x in timed]

    per_content: dict[int, list[int]] = defaultdict(list)
    for x in sessions:
        for r in x.get("ratings") or []:
            per_content[r["content_id"]].append(r["rating"])
    pairs = [(judge_scores[cid], statistics.fmean(v)) for cid, v in per_content.items() if cid in judge_scores]
    rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])

    result = {
        "n_sessions": len(sessions),
        "quality": {"mean": _r(statistics.fmean(all_ratings)) if all_ratings else None,
                    "n_ratings": len(all_ratings)},
        "judge_correlation": {"spearman": _r(rho), "pearson": _r(pearson([p[0] for p in pairs], [p[1] for p in pairs])),
                              "n_contents": len(pairs),
                              "points": [{"judge": j, "human": _r(h)} for j, h in pairs]},
        "time": {"median_without_s": _r(statistics.median(t_without), 1) if timed else None,
                 "median_with_s": _r(statistics.median(t_with), 1) if timed else None,
                 "mean_reduction": _r(statistics.fmean(reductions), 3) if reductions else None,
                 "n": len(timed)},
        "sus": {"mean": _r(statistics.fmean(sus), 1) if sus else None,
                "sd": _r(statistics.stdev(sus), 1) if len(sus) > 1 else None,
                "min": min(sus) if sus else None, "max": max(sus) if sus else None, "n": len(sus)},
    }
    values = {"quality": result["quality"]["mean"], "judge_correlation": result["judge_correlation"]["spearman"],
              "time_reduction": result["time"]["mean_reduction"], "sus": result["sus"]["mean"]}
    result["objectives"] = {k: {"target": OBJECTIVES[k], "value": v, "met": None if v is None else v >= OBJECTIVES[k]}
                            for k, v in values.items()}
    return result


def report_markdown(summary: dict, brand: str, model: str) -> str:
    """Section « Étude utilisateurs » prête à coller dans le rapport final."""
    o, t, q, j, s = summary["objectives"], summary["time"], summary["quality"], summary["judge_correlation"], summary["sus"]

    def fmt(v, suffix="", pct=False):
        if v is None:
            return "non mesuré"
        return f"{v * 100:.0f} %" if pct else f"{v}{suffix}"

    def ok(key):
        met = o[key]["met"]
        return "non mesuré" if met is None else ("atteint" if met else "non atteint")

    n = summary["n_sessions"]
    lines = [
        "# Étude utilisateurs — MarketGen AI", "",
        f"{n} testeur{'s' if n > 1 else ''}, marque de test « {brand} », modèle de génération `{model}`.", "",
        "## Protocole", "",
        "1. Tâche sans l'outil : rédiger un post Instagram de vente pour un produit de la marque, chronométré.",
        "2. Tâche avec l'outil : même consigne avec MarketGen AI (génération, choix, retouches), chronométrée.",
        "   L'ordre des deux tâches alterne d'un testeur à l'autre pour neutraliser l'effet d'apprentissage.",
        "3. Notation à l'aveugle : chaque testeur note de 1 à 5 les mêmes contenus générés, présentés dans un ordre",
        "   aléatoire et sans le score du juge.",
        "4. Questionnaire SUS (10 affirmations, échelle de 1 à 5) et commentaire libre.", "",
        "## Résultats", "",
        "| Critère | Indicateur | Objectif | Résultat | Statut |",
        "| --- | --- | --- | --- | --- |",
        f"| Qualité perçue | Note moyenne des testeurs ({q['n_ratings']} notes) | ≥ 4 / 5 | {fmt(q['mean'], ' / 5')} | {ok('quality')} |",
        f"| Fiabilité du juge | Spearman juge / note humaine moyenne ({j['n_contents']} contenus) | ≥ 0,6 | {fmt(j['spearman'])} | {ok('judge_correlation')} |",
        f"| Gain de temps | Réduction moyenne du temps de rédaction ({t['n']} testeurs) | ≥ 60 % | {fmt(t['mean_reduction'], pct=True)} | {ok('time_reduction')} |",
        f"| Satisfaction | Score SUS moyen ({s['n']} testeurs) | ≥ 70 | {fmt(s['mean'], ' / 100')} | {ok('sus')} |",
        "",
        f"Temps médian : {fmt(t['median_without_s'], ' s')} sans l'outil, {fmt(t['median_with_s'], ' s')} avec. "
        f"SUS : écart-type {fmt(s['sd'])}, de {fmt(s['min'])} à {fmt(s['max'])}. "
        f"Corrélation de Pearson juge / humains : {fmt(j['pearson'])}.", "",
        "## Limites", "",
        "- Échantillon réduit et non représentatif (entourage, étudiants) : les résultats sont indicatifs.",
        "- Une seule marque et une seule tâche de rédaction.",
        "- Avec peu de contenus notés, la corrélation de Spearman a un intervalle de confiance large.",
    ]
    return "\n".join(lines) + "\n"
