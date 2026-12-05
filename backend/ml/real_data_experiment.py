"""Évaluation du modèle d'engagement sur des données RÉELLES (Kaggle, Instagram Reels 2026).

Source : « Instagram Reels: Virality & Engagement Trends 2026 » (Kaggle, harishyadav0506),
88 Reels publics de créateurs indiens, collectés via Apify. Fichier attendu :
ml/data/instagram_reels_clean.csv

Choix méthodologiques
- L'engagement dépend surtout du créateur (taille et fidélité de son audience). On prédit donc
  la performance d'un post PAR RAPPORT AUX AUTRES POSTS DU MÊME COMPTE (tertiles par créateur) :
  c'est exactement la question qu'une marque se pose (« ce post fera-t-il mieux que d'habitude ? »).
- Les créateurs avec moins de 6 posts sont exclus (impossible de définir leur niveau habituel).
- Les heures sont converties de UTC vers l'heure locale des créateurs (Inde, UTC+5:30).

Expériences
  A. Transfert : le modèle entraîné sur les données simulées est testé sur les vraies données.
     → Les hypothèses du jeu simulé tiennent-elles dans la réalité ?
  B. Réel seul : validation croisée stratifiée répétée (5 plis × 20 répétitions).
  C. Généralisation à un compte inconnu : validation « un créateur exclu » (leave-one-group-out).
  D. Hybride : données simulées + données réelles (pondérées), évaluées sur les plis réels.

  E. Tâche simplifiée (au-dessus / en dessous de la médiane du compte) + test de permutation :
     le modèle fait-il significativement mieux que le hasard ?

Usage : python ml/real_data_experiment.py [--export]
  --export : remplace le modèle de l'application, SEULEMENT si un modèle bat le hasard de façon
             significative (p < 0,05). Sinon le modèle existant est conservé.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import LeaveOneGroupOut, RepeatedStratifiedKFold, StratifiedKFold, permutation_test_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.ml.features import FEATURE_LABELS, FEATURE_NAMES, extract_features  # noqa: E402

DATA = Path(__file__).parent / "data"
REPORTS = Path(__file__).parent / "reports"
MODEL_DIR = ROOT / "app" / "ml"
LABELS = ["faible", "moyen", "eleve"]
MIN_POSTS = 6
SEED = 42


def load_real() -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    df = pd.read_csv(DATA / "instagram_reels_clean.csv")
    counts = df["creator_handle"].value_counts()
    df = df[df["creator_handle"].isin(counts[counts >= MIN_POSTS].index)].copy()
    ts = pd.to_datetime(df["timestamp_utc"], utc=True).dt.tz_convert("Asia/Kolkata")
    df["hour"], df["weekday"] = ts.dt.hour, ts.dt.weekday
    X = pd.DataFrame([
        extract_features(str(r.caption), "instagram", int(r.hour), int(r.weekday)) for r in df.itertuples()
    ])[FEATURE_NAMES]
    # Tertiles du taux d'engagement au sein de chaque créateur
    y = np.zeros(len(df), dtype=int)
    for creator in df["creator_handle"].unique():
        m = (df["creator_handle"] == creator).to_numpy()
        rates = df.loc[m, "engagement_rate_pct"].to_numpy()
        y[m] = np.digitize(rates, np.quantile(rates, [1 / 3, 2 / 3]))
    return df.reset_index(drop=True), X.to_numpy(np.float32), y


def load_synthetic() -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(DATA / "posts_synthetic.csv")
    X = pd.DataFrame([
        extract_features(str(r.text), r.platform, int(r.hour), int(r.weekday)) for r in df.itertuples()
    ])[FEATURE_NAMES]
    y = np.zeros(len(df), dtype=int)
    for p in df["platform"].unique():
        m = (df["platform"] == p).to_numpy()
        rates = df.loc[m, "engagement_rate"].to_numpy()
        y[m] = np.digitize(rates, np.quantile(rates, [1 / 3, 2 / 3]))
    return X.to_numpy(np.float32), y


def models() -> dict:
    return {
        "Hasard (tirage aléatoire)": lambda: DummyClassifier(strategy="stratified", random_state=SEED),
        "Régression logistique": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=0.3)),
        "Random Forest": lambda: RandomForestClassifier(n_estimators=300, max_depth=4, min_samples_leaf=3,
                                                         random_state=SEED, n_jobs=-1),
        "XGBoost": lambda: xgb.XGBClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8,
                                             colsample_bytree=0.8, min_child_weight=2,
                                             objective="multi:softprob", eval_metric="mlogloss", random_state=SEED),
    }


def f1(y_true, y_pred) -> float:
    return float(f1_score(y_true, y_pred, average="macro", labels=[0, 1, 2], zero_division=0))


def summarize(scores: list[float]) -> dict:
    return {"mean": round(float(np.mean(scores)), 3), "std": round(float(np.std(scores)), 3)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()

    df, X, y = load_real()
    groups = df["creator_handle"].to_numpy()
    Xs, ys = load_synthetic()
    print(f"Données réelles : {len(df)} Reels, {len(set(groups))} créateurs, classes {np.bincount(y).tolist()}")
    results: dict = {}

    # A. Transfert du modèle synthétique actuel
    booster = xgb.Booster()
    booster.load_model(MODEL_DIR / "engagement_model.json")
    pred = booster.predict(xgb.DMatrix(X, feature_names=FEATURE_NAMES)).argmax(axis=1)
    results["A_transfert_synthetique"] = {"f1_macro": round(f1(y, pred), 3)}
    print("A. Modèle simulé testé sur le réel :", results["A_transfert_synthetique"])

    # B. Réel seul, validation croisée répétée
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=SEED)
    results["B_reel_cv"] = {}
    for name, make in models().items():
        scores = []
        for tr, te in cv.split(X, y):
            m = make().fit(X[tr], y[tr])
            scores.append(f1(y[te], m.predict(X[te])))
        results["B_reel_cv"][name] = summarize(scores)
        print(f"B. {name:28s}", results["B_reel_cv"][name])

    # C. Un créateur exclu
    results["C_createur_inconnu"] = {}
    for name, make in models().items():
        scores = []
        for tr, te in LeaveOneGroupOut().split(X, y, groups):
            m = make().fit(X[tr], y[tr])
            scores.append(f1(y[te], m.predict(X[te])))
        results["C_createur_inconnu"][name] = summarize(scores)
        print(f"C. {name:28s}", results["C_createur_inconnu"][name])

    # D. Hybride : simulé + réel (poids des posts réels augmenté), XGBoost
    hybrid_scores, real_w = [], 40.0
    for tr, te in cv.split(X, y):
        Xh = np.vstack([Xs, X[tr]])
        yh = np.concatenate([ys, y[tr]])
        w = np.concatenate([np.ones(len(ys)), np.full(len(tr), real_w)])
        m = models()["XGBoost"]().fit(Xh, yh, sample_weight=w)
        hybrid_scores.append(f1(y[te], m.predict(X[te])))
    results["D_hybride_xgboost"] = summarize(hybrid_scores)
    print("D. Hybride simulé + réel (XGBoost)", results["D_hybride_xgboost"])

    # E. Tâche binaire + test de permutation (AUC ROC)
    yb = np.zeros(len(df), dtype=int)
    for creator in df["creator_handle"].unique():
        m = (df["creator_handle"] == creator).to_numpy()
        rates = df.loc[m, "engagement_rate_pct"].to_numpy()
        yb[m] = (rates > np.median(rates)).astype(int)
    results["E_binaire_permutation"] = {}
    cv5 = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    for name in ("Régression logistique", "Random Forest"):
        score, perm, pval = permutation_test_score(models()[name](), X, yb, cv=cv5, scoring="roc_auc",
                                                   n_permutations=300, random_state=SEED, n_jobs=-1)
        results["E_binaire_permutation"][name] = {"auc": round(float(score), 3),
                                                  "auc_hasard": round(float(perm.mean()), 3),
                                                  "p_value": round(float(pval), 3)}
        print(f"E. {name:28s}", results["E_binaire_permutation"][name])
    significant = any(v["p_value"] < 0.05 and v["auc"] > 0.5 for v in results["E_binaire_permutation"].values())
    results["signal_significatif"] = significant

    # Importance des variables sur le réel (XGBoost entraîné sur tout le réel, |SHAP| moyen)
    full = models()["XGBoost"]().fit(X, y)
    contribs = full.get_booster().predict(xgb.DMatrix(X, feature_names=FEATURE_NAMES), pred_contribs=True)
    imp = np.abs(contribs[:, :, :-1]).mean(axis=(0, 1))
    top = sorted(zip(FEATURE_NAMES, imp), key=lambda t: -t[1])[:8]

    # Choix du modèle exporté : le meilleur entre réel seul (XGBoost) et hybride, sur la CV réelle
    real_xgb = results["B_reel_cv"]["XGBoost"]["mean"]
    use_hybrid = results["D_hybride_xgboost"]["mean"] >= real_xgb
    chosen = "Hybride simulé + réel (XGBoost)" if use_hybrid else "XGBoost réel seul"
    results["modele_retenu"] = chosen

    if not significant:
        chosen = "aucun (modèle simulé conservé, signalé comme non validé)"
        results["modele_retenu"] = chosen

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "real_data_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(df, y, results, top, chosen)

    if args.export and not significant:
        meta_path = MODEL_DIR / "engagement_meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["real_data_validation"] = {
            "dataset": "instagram_reels_clean.csv (Kaggle, 83 Reels réels)",
            "f1_macro_transfert": results["A_transfert_synthetique"]["f1_macro"],
            "auc_binaire": results["E_binaire_permutation"],
            "validated": False,
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Aucun signal significatif : modèle conservé, métadonnées mises à jour (non validé).")
    elif args.export:
        if use_hybrid:
            final = models()["XGBoost"]().fit(
                np.vstack([Xs, X]), np.concatenate([ys, y]),
                sample_weight=np.concatenate([np.ones(len(ys)), np.full(len(y), real_w)]))
        else:
            final = full
        final.save_model(MODEL_DIR / "engagement_model.json")
        meta = json.loads((MODEL_DIR / "engagement_meta.json").read_text(encoding="utf-8"))
        meta.update({
            "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dataset": "instagram_reels_clean.csv (Kaggle, réel)" + (" + posts_synthetic.csv" if use_hybrid else ""),
            "synthetic_data": False,
            "n_samples": int(len(y) + (len(ys) if use_hybrid else 0)),
            "n_real_samples": int(len(y)),
            "selected_model": chosen,
            "real_data_validation": {
                "f1_macro_cv": results["D_hybride_xgboost" if use_hybrid else "B_reel_cv"]
                if use_hybrid else results["B_reel_cv"]["XGBoost"],
                "f1_macro_baseline": results["B_reel_cv"]["Hasard (tirage aléatoire)"],
                "validated": True,
            },
            "top_features": {k: round(float(v), 4) for k, v in top},
        })
        (MODEL_DIR / "engagement_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Modèle exporté :", chosen)


def write_report(df, y, r, top, chosen) -> None:
    b, c = r["B_reel_cv"], r["C_createur_inconnu"]
    fmt = lambda s: f"{s['mean']:.2f} ± {s['std']:.2f}"  # noqa: E731
    lines = [
        "# Rapport — modèle d'engagement sur données réelles", "",
        "## Données", "",
        "- Source : *Instagram Reels: Virality & Engagement Trends 2026* (Kaggle), collecte Apify sur profils publics",
        f"- {len(df)} Reels de {df['creator_handle'].nunique()} créateurs (comptes de moins de {MIN_POSTS} posts exclus)",
        "- Cible : performance du post **par rapport aux autres posts du même compte** "
        f"(tertiles du taux d'engagement par créateur) · répartition {np.bincount(y).tolist()}",
        "- Heures converties en heure locale des créateurs (UTC+5:30)", "",
        "## Résultats (F1 macro, 3 classes ; hasard ≈ 0,33)", "",
        "| Expérience | F1 macro |", "| --- | --- |",
        f"| A. Modèle entraîné sur données simulées, testé sur le réel | {r['A_transfert_synthetique']['f1_macro']:.2f} |",
        *[f"| B. Réel seul, CV 5×20 — {k} | {fmt(v)} |" for k, v in b.items()],
        *[f"| C. Créateur inconnu (un compte exclu) — {k} | {fmt(v)} |" for k, v in c.items()],
        f"| D. Hybride simulé + réel, XGBoost (CV 5×20) | {fmt(r['D_hybride_xgboost'])} |", "",
        "## Test de significativité (tâche binaire : au-dessus / en dessous de la médiane du compte)", "",
        "| Modèle | AUC ROC | AUC moyenne sous hasard | p-value (300 permutations) |", "| --- | --- | --- | --- |",
        *[f"| {k} | {v['auc']:.2f} | {v['auc_hasard']:.2f} | {v['p_value']:.3f} |" for k, v in r["E_binaire_permutation"].items()], "",
        "## Conclusion", "",
        ("Aucun modèle ne fait significativement mieux que le hasard sur ces données réelles. "
         "Le modèle entraîné sur les données simulées ne se transfère pas non plus (F1 proche du hasard) : "
         "les règles marketing encodées dans le jeu simulé (longueur, hashtags, heure, emojis) n'expliquent pas, "
         "à elles seules, la performance réelle de ces Reels."
         if not r["signal_significatif"] else
         f"Un signal significatif est détecté. Modèle retenu : **{chosen}**."), "",
        "Décision : la prédiction d'engagement reste affichée dans l'application comme **estimation indicative "
        "fondée sur des règles marketing générales**, et non comme une prédiction validée."
        if not r["signal_significatif"] else "", "",
        "## Variables les plus influentes sur les données réelles (|SHAP| moyen)", "",
        "Calculée sur un modèle qui ne bat pas le hasard : à lire comme une description des données, "
        "pas comme des leviers d'engagement.", "",
        "| Variable | Importance |", "| --- | --- |",
        *[f"| {FEATURE_LABELS[k]} | {v:.3f} |" for k, v in top], "",
        "## Pourquoi ce résultat et limites", "",
        "- 83 Reels exploitables, c'est très peu : les scores varient fortement d'un pli à l'autre (voir les écarts-types).",
        "- Un seul réseau (Instagram Reels) et des créateurs indiens anglophones / hindiphones : "
        "la transposition au public marocain et à la darija reste à valider.",
        "- Les variables ne décrivent que la forme du texte et le moment de publication ; la vidéo elle-même, "
        "principal moteur d'un Reel, n'est pas observée. C'est l'explication la plus probable.",
        "- Pistes : ajouter des variables visuelles (embeddings d'image/vidéo), des embeddings du texte, "
        "et beaucoup plus de posts (plusieurs milliers).",
        "- Perspective : collecter les publications réelles d'une marque marocaine (export Meta Business Suite) "
        "et réentraîner avec `train_engagement.py --csv`.",
    ]
    (REPORTS / "real_data_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
