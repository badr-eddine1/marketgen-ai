"""Étude du modèle d'engagement sur un grand jeu de données réel (Kaggle « Instagram Data »).

Source : https://www.kaggle.com/datasets/propriyam/instagram-data — publications Instagram publiques
(texte, likes, commentaires, date, abonnés, type de média). Fichier : ml/data/instagram_data.csv

Question posée, comme dans l'application : « ce post fera-t-il mieux que d'habitude POUR CE COMPTE ? »
- Cible binaire : taux d'engagement du post au-dessus de la médiane des posts du même compte.
- Cible 3 classes : tertiles par compte (faible / moyen / élevé), celle utilisée par l'application.
- Évaluation par comptes INCONNUS : GroupKFold (5 plis), aucun compte n'est à la fois en
  entraînement et en test. Test de permutation pour vérifier que le résultat n'est pas dû au hasard.

Familles de variables comparées
  1. Forme du texte + horaire (les 21 variables actuelles de l'application)
  2. + type de média (vidéo, carrousel)
  3. Contenu du texte (TF-IDF mots, multilingue)
  4. Tout combiné

Usage : python ml/engagement_study.py [--export]
  --export : si le meilleur modèle bat le hasard (p < 0,05), il remplace le modèle de l'application.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import GroupKFold, permutation_test_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.ml.features import FEATURE_LABELS, FEATURE_NAMES, extract_features  # noqa: E402

DATA = Path(__file__).parent / "data" / "instagram_data.csv"
REPORTS = Path(__file__).parent / "reports"
MODEL_DIR = ROOT / "app" / "ml"
MIN_POSTS = 8
SEED = 42
MEDIA = ["is_video", "multiple_images"]


def load() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    for col in ("likes", "comments", "followers", "created_at"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["likes", "followers", "created_at"])
    df = df[df["followers"] > 0].drop_duplicates("shortcode")
    for col in MEDIA:
        df[col] = df[col].astype(str).str.lower().eq("true").astype(int)
    df["caption"] = df["caption"].fillna("")
    df["er"] = (df["likes"] + df["comments"].fillna(0)) / df["followers"]
    counts = df["owner_username"].value_counts()
    df = df[df["owner_username"].isin(counts[counts >= MIN_POSTS].index)].copy()
    # Heure UTC : le fuseau des comptes n'est pas connu (limite documentée)
    ts = pd.to_datetime(df["created_at"], unit="s", utc=True)
    hours, weekdays = ts.dt.hour, ts.dt.weekday
    feats = pd.DataFrame([extract_features(c, "instagram", int(h), int(w))
                          for c, h, w in zip(df["caption"], hours, weekdays)], index=df.index)
    df = pd.concat([df, feats[FEATURE_NAMES]], axis=1)
    # Cibles relatives au compte
    df["y_bin"] = 0
    df["y_3"] = 0
    for _, g in df.groupby("owner_username"):
        df.loc[g.index, "y_bin"] = (g["er"] > g["er"].median()).astype(int)
        df.loc[g.index, "y_3"] = np.digitize(g["er"], np.quantile(g["er"], [1 / 3, 2 / 3]))
    return df.reset_index(drop=True)


FORM = [f for f in FEATURE_NAMES if not f.startswith("platform_")]


def pipelines() -> dict:
    tfidf = lambda: TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_features=30000, sublinear_tf=True)  # noqa: E731
    lr = lambda C=1.0: LogisticRegression(C=C, max_iter=4000)  # noqa: E731
    xgb = lambda: XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,  # noqa: E731
                                colsample_bytree=0.8, eval_metric="logloss", random_state=SEED, n_jobs=-1)
    return {
        "1. Forme + horaire (XGBoost)": make_pipeline(
            ColumnTransformer([("num", "passthrough", FORM)]), xgb()),
        "2. Forme + horaire + type de média (XGBoost)": make_pipeline(
            ColumnTransformer([("num", "passthrough", FORM + MEDIA)]), xgb()),
        "3. Contenu du texte (TF-IDF + rég. logistique)": make_pipeline(
            ColumnTransformer([("txt", tfidf(), "caption")]), lr(1.0)),
        "4. Tout combiné (TF-IDF + variables, rég. logistique)": make_pipeline(
            ColumnTransformer([("txt", tfidf(), "caption"),
                               ("num", StandardScaler(), FORM + MEDIA)]), lr(0.5)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--permutations", type=int, default=100)
    args = parser.parse_args()

    df = load()
    groups = df["owner_username"].to_numpy()
    print(f"{len(df)} posts, {df['owner_username'].nunique()} comptes, {df['caption'].str.len().gt(0).mean():.0%} avec texte")
    cv = GroupKFold(n_splits=5)
    results: dict = {"n_posts": int(len(df)), "n_comptes": int(df["owner_username"].nunique()), "modeles": {}}

    # Transfert du modèle actuel de l'application (données simulées)
    import xgboost as xgbmod
    booster = xgbmod.Booster()
    booster.load_model(MODEL_DIR / "engagement_model.json")
    proba = booster.predict(xgbmod.DMatrix(df[FEATURE_NAMES].to_numpy(np.float32), feature_names=FEATURE_NAMES))
    results["transfert_modele_actuel"] = {
        "auc_binaire": round(float(roc_auc_score(df["y_bin"], proba[:, 2])), 3),
        "f1_3_classes": round(float(f1_score(df["y_3"], proba.argmax(1), average="macro")), 3),
    }
    print("Modèle actuel (simulé) :", results["transfert_modele_actuel"])

    best_name, best_auc = None, 0.0
    for name, pipe in pipelines().items():
        aucs, f1s = [], []
        for tr, te in cv.split(df, df["y_bin"], groups):
            pipe.fit(df.iloc[tr], df["y_bin"].iloc[tr])
            aucs.append(roc_auc_score(df["y_bin"].iloc[te], pipe.predict_proba(df.iloc[te])[:, 1]))
        for tr, te in cv.split(df, df["y_3"], groups):
            pipe.fit(df.iloc[tr], df["y_3"].iloc[tr])
            f1s.append(f1_score(df["y_3"].iloc[te], pipe.predict(df.iloc[te]), average="macro"))
        results["modeles"][name] = {
            "auc_binaire": round(float(np.mean(aucs)), 3), "auc_std": round(float(np.std(aucs)), 3),
            "f1_3_classes": round(float(np.mean(f1s)), 3), "f1_std": round(float(np.std(f1s)), 3),
        }
        print(name, results["modeles"][name])
        if np.mean(aucs) > best_auc:
            best_name, best_auc = name, float(np.mean(aucs))

    # Test de permutation sur le meilleur modèle (labels permutés au sein de chaque compte)
    score, perm, pval = permutation_test_score(
        pipelines()[best_name], df, df["y_bin"], groups=groups, cv=cv, scoring="roc_auc",
        n_permutations=args.permutations, random_state=SEED, n_jobs=-1)
    results["meilleur_modele"] = best_name
    results["permutation"] = {"auc": round(float(score), 3), "auc_hasard_moyenne": round(float(perm.mean()), 3),
                              "auc_hasard_max": round(float(perm.max()), 3), "p_value": round(float(pval), 4),
                              "n_permutations": args.permutations}
    significant = pval < 0.05 and score > 0.5
    results["signal_significatif"] = bool(significant)
    print("Permutation :", results["permutation"])

    # Variables les plus influentes (modèle 2, gain XGBoost) et mots les plus associés (modèle 3)
    m2 = pipelines()["2. Forme + horaire + type de média (XGBoost)"].fit(df, df["y_bin"])
    gains = m2[-1].get_booster().get_score(importance_type="gain")
    cols = FORM + MEDIA
    feat_imp = sorted(((cols[int(k[1:])], v) for k, v in gains.items()), key=lambda t: -t[1])[:8]
    m3 = pipelines()["3. Contenu du texte (TF-IDF + rég. logistique)"].fit(df, df["y_bin"])
    vocab = m3[0].named_transformers_["txt"].get_feature_names_out()
    coefs = m3[-1].coef_[0]
    order = np.argsort(coefs)
    results["mots_positifs"] = [vocab[i] for i in order[::-1][:15]]
    results["mots_negatifs"] = [vocab[i] for i in order[:15]]
    results["variables_importantes"] = [(k, round(float(v), 2)) for k, v in feat_imp]
    media_effect = df.groupby("is_video")["y_bin"].mean().round(3).to_dict()
    carousel_effect = df.groupby("multiple_images")["y_bin"].mean().round(3).to_dict()
    results["effet_video"] = {("vidéo" if k else "image"): v for k, v in media_effect.items()}
    results["effet_carrousel"] = {("carrousel" if k else "simple"): v for k, v in carousel_effect.items()}

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "engagement_study_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2),
                                                           encoding="utf-8")
    write_report(results)

    if args.export and significant:
        final = pipelines()[best_name].fit(df, df["y_3"])
        export_json(final, best_name)
        meta_path = MODEL_DIR / "engagement_meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["real_model"] = {
            "file": "engagement_real.json",
            "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dataset": "instagram_data.csv (Kaggle, posts Instagram réels)",
            "n_posts": int(len(df)), "n_comptes": int(df["owner_username"].nunique()),
            "model": best_name, "platforms": ["instagram"],
            "auc_binaire_comptes_inconnus": results["permutation"]["auc"],
            "p_value": results["permutation"]["p_value"],
            "f1_3_classes": results["modeles"][best_name]["f1_3_classes"],
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Modèle exporté :", best_name)


def export_json(pipe, name: str) -> None:
    """Sérialise TF-IDF + standardisation + régression logistique en JSON (inférence numpy dans l'app)."""
    ct = pipe[0]
    vec = ct.named_transformers_["txt"]
    scaler = ct.named_transformers_["num"]
    clf = pipe[-1]
    payload = {
        "name": name,
        "classes": ["faible", "moyen", "eleve"],
        "ngram_range": list(vec.ngram_range),
        "vocabulary": {t: int(i) for t, i in vec.vocabulary_.items()},
        "idf": [round(float(v), 5) for v in vec.idf_],
        "num_columns": FORM + MEDIA,
        "num_mean": [round(float(v), 6) for v in scaler.mean_],
        "num_scale": [round(float(v), 6) for v in scaler.scale_],
        "coef": [[round(float(v), 5) for v in row] for row in clf.coef_],
        "intercept": [round(float(v), 6) for v in clf.intercept_],
    }
    (MODEL_DIR / "engagement_real.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def write_report(r: dict) -> None:
    rows = "\n".join(f"| {k} | {v['auc_binaire']:.3f} ± {v['auc_std']:.3f} | {v['f1_3_classes']:.3f} ± {v['f1_std']:.3f} |"
                     for k, v in r["modeles"].items())
    p = r["permutation"]
    t = r["transfert_modele_actuel"]
    text = f"""# Étude — prédiction de l'engagement sur {r['n_posts']} posts Instagram réels

- Source : *Instagram Data* (Kaggle, propriyam) — {r['n_posts']} posts uniques de {r['n_comptes']} comptes
  (comptes d'au moins {MIN_POSTS} posts, doublons supprimés)
- Question : le post fera-t-il **mieux que d'habitude pour ce compte** ? (au-dessus de la médiane du compte)
- Évaluation sur des **comptes jamais vus** à l'entraînement (GroupKFold, 5 plis)

## Résultats (hasard : AUC 0,50 · F1 3 classes ≈ 0,33)

| Variables utilisées | AUC binaire | F1 macro 3 classes |
| --- | --- | --- |
| Modèle actuel de l'application (entraîné sur données simulées) | {t['auc_binaire']:.3f} | {t['f1_3_classes']:.3f} |
{rows}

## Le meilleur modèle bat-il le hasard ?

Meilleur modèle : **{r['meilleur_modele']}**. Test de permutation ({p['n_permutations']} permutations des
étiquettes au sein de chaque compte) : AUC {p['auc']:.3f} contre {p['auc_hasard_moyenne']:.3f} en moyenne
sous le hasard (maximum {p['auc_hasard_max']:.3f}), **p ≤ {p['p_value']}** (plus petite valeur possible avec {p['n_permutations']} permutations).

{"**Oui : le signal est statistiquement significatif**, mais modeste." if r['signal_significatif'] else "**Non** : pas de signal significatif."}

## Ce que disent les données

- Part des posts au-dessus de la médiane de leur compte : vidéos {r['effet_video'].get('vidéo', '—')}, images {r['effet_video'].get('image', '—')}
- Carrousels {r['effet_carrousel'].get('carrousel', '—')}, posts simples {r['effet_carrousel'].get('simple', '—')}
- Variables les plus utiles (gain XGBoost) : {', '.join(FEATURE_LABELS.get(k, {'is_video': 'Vidéo', 'multiple_images': 'Carrousel'}.get(k, k)) for k, _ in r['variables_importantes'])}
- Mots associés à un meilleur engagement : {', '.join(r['mots_positifs'])}
- Mots associés à un moins bon engagement : {', '.join(r['mots_negatifs'])}

## Limites

- Comptes majoritairement anglophones et internationaux (influenceurs, marques) : pas de darija.
- Heures en UTC (fuseau des comptes inconnu) : l'effet de l'horaire est sous-estimé.
- L'image ou la vidéo elle-même n'est pas analysée, seulement son type.
"""
    (REPORTS / "engagement_study_report.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
