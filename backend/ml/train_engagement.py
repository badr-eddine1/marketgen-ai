"""Entraîne le modèle de prédiction d'engagement (IA-7) et produit un rapport d'évaluation.

Cible : niveau d'engagement relatif à la plateforme (faible / moyen / élevé), défini par les
tertiles du taux d'engagement AU SEIN de chaque plateforme (un « bon » taux n'est pas le même sur
LinkedIn et TikTok).

Compare 3 modèles (régression logistique, Random Forest, XGBoost) sur un jeu de test stratifié
(20 %) + validation croisée 5 plis. Le modèle XGBoost est exporté pour l'API car il fournit des
explications SHAP natives (contributions par variable).

Usage :
  python ml/train_engagement.py                         # jeu simulé (ml/data/posts_synthetic.csv)
  python ml/train_engagement.py --csv mes_posts.csv     # données réelles

Format CSV réel accepté :
  - colonnes obligatoires : text, platform (instagram|facebook|linkedin|tiktok)
  - engagement : soit `engagement_rate`, soit `likes` (+ `comments`, `shares` optionnels) et `followers`
  - timing (optionnel) : `hour` (0-23) et `weekday` (0=lundi), ou `timestamp` (ISO)
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.ml.features import FEATURE_LABELS, FEATURE_NAMES, PLATFORMS, extract_features  # noqa: E402

LABELS = ["faible", "moyen", "eleve"]
MODEL_DIR = ROOT / "app" / "ml"
REPORT_DIR = Path(__file__).resolve().parent / "reports"


def load(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    missing = {"text", "platform"} - set(df.columns)
    if missing:
        raise SystemExit(f"Colonnes manquantes : {missing}")
    df["platform"] = df["platform"].str.lower().str.strip()
    df = df[df["platform"].isin(PLATFORMS)].copy()
    if "engagement_rate" not in df.columns:
        if not {"likes", "followers"} <= set(df.columns):
            raise SystemExit("Il faut `engagement_rate` ou bien `likes` et `followers`.")
        inter = df["likes"].fillna(0)
        for col in ("comments", "shares"):
            if col in df.columns:
                inter = inter + df[col].fillna(0)
        df["engagement_rate"] = inter / df["followers"].clip(lower=1)
    if "hour" not in df.columns or "weekday" not in df.columns:
        if "timestamp" in df.columns:
            ts = pd.to_datetime(df["timestamp"], errors="coerce")
            df["hour"], df["weekday"] = ts.dt.hour.fillna(19), ts.dt.weekday.fillna(2)
        else:
            df["hour"], df["weekday"] = 19, 2
    df = df.dropna(subset=["text", "engagement_rate"])
    return df


def build(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    X = pd.DataFrame([
        extract_features(str(r.text), r.platform, int(r.hour), int(r.weekday)) for r in df.itertuples()
    ])[FEATURE_NAMES]
    # Tertiles par plateforme
    y = np.zeros(len(df), dtype=int)
    for platform in PLATFORMS:
        mask = (df["platform"] == platform).to_numpy()
        if mask.sum() < 3:
            continue
        rates = df.loc[mask, "engagement_rate"].to_numpy()
        q1, q2 = np.quantile(rates, [1 / 3, 2 / 3])
        y[mask] = np.digitize(rates, [q1, q2])
    return X, y


def plot_reports(cm: np.ndarray, importances: pd.Series) -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ax.imshow(cm, cmap="Oranges")
    ax.set_xticks(range(3), LABELS)
    ax.set_yticks(range(3), LABELS)
    ax.set_xlabel("Prédit")
    ax.set_ylabel("Réel")
    for i in range(3):
        for j in range(3):
            ax.text(j, i, cm[i, j], ha="center", va="center")
    ax.set_title("Matrice de confusion (XGBoost)")
    fig.tight_layout()
    fig.savefig(REPORT_DIR / "confusion_matrix.png", dpi=150)
    files.append("confusion_matrix.png")
    plt.close(fig)

    top = importances.sort_values().tail(12)
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.barh([FEATURE_LABELS[n] for n in top.index], top.values, color="#c2532d")
    ax.set_title("Importance moyenne |SHAP| (XGBoost)")
    fig.tight_layout()
    fig.savefig(REPORT_DIR / "feature_importance.png", dpi=150)
    files.append("feature_importance.png")
    plt.close(fig)
    return files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", default=str(Path(__file__).parent / "data" / "posts_synthetic.csv"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    csv_path = Path(args.csv)
    synthetic = "synthetic" in csv_path.name

    df = load(csv_path)
    X, y = build(df)
    print(f"{len(df)} publications · répartition des classes : {np.bincount(y, minlength=3).tolist()}")
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=args.seed)

    models = {
        "Régression logistique": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
        "Random Forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=3, random_state=args.seed, n_jobs=-1),
        "XGBoost": XGBClassifier(n_estimators=350, max_depth=4, learning_rate=0.05, subsample=0.9,
                                 colsample_bytree=0.9, objective="multi:softprob", eval_metric="mlogloss",
                                 random_state=args.seed),
    }
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=args.seed)
    results = {}
    for name, model in models.items():
        cv_f1 = cross_val_score(model, X_train, y_train, cv=cv, scoring="f1_macro")
        model.fit(X_train, y_train)
        proba = model.predict_proba(X_test)
        pred = proba.argmax(axis=1)
        results[name] = {
            "accuracy": round(float(accuracy_score(y_test, pred)), 3),
            "f1_macro": round(float(f1_score(y_test, pred, average="macro")), 3),
            "roc_auc_ovr": round(float(roc_auc_score(y_test, proba, multi_class="ovr")), 3),
            "cv_f1_mean": round(float(cv_f1.mean()), 3),
            "cv_f1_std": round(float(cv_f1.std()), 3),
        }
        print(f"{name:24s} {results[name]}")

    xgb: XGBClassifier = models["XGBoost"]
    pred = xgb.predict(X_test)
    cm = confusion_matrix(y_test, pred)
    print(classification_report(y_test, pred, target_names=LABELS))

    # Importance SHAP moyenne (contributions natives de XGBoost)
    contribs = xgb.get_booster().predict(__import__("xgboost").DMatrix(X_test), pred_contribs=True)
    # forme (n, classes, features+1) : on moyenne |SHAP| sur classes et observations
    shap_abs = np.abs(contribs[:, :, :-1]).mean(axis=(0, 1))
    importances = pd.Series(shap_abs, index=FEATURE_NAMES)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    xgb.save_model(MODEL_DIR / "engagement_model.json")
    meta = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": csv_path.name,
        "synthetic_data": synthetic,
        "n_samples": int(len(df)),
        "labels": LABELS,
        "features": FEATURE_NAMES,
        "metrics": results,
        "selected_model": "XGBoost",
        "confusion_matrix": cm.tolist(),
        "top_features": {k: round(float(v), 4) for k, v in importances.sort_values(ascending=False).head(10).items()},
    }
    (MODEL_DIR / "engagement_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    figures = plot_reports(cm, importances)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    rows = "\n".join(
        f"| {n} | {r['accuracy']} | {r['f1_macro']} | {r['roc_auc_ovr']} | {r['cv_f1_mean']} ± {r['cv_f1_std']} |"
        for n, r in results.items()
    )
    report = f"""# Rapport — modèle de prédiction d'engagement

- Données : `{csv_path.name}` ({len(df)} publications){' — **jeu SIMULÉ**, à remplacer par des données réelles' if synthetic else ''}
- Cible : niveau d'engagement (faible / moyen / élevé) par tertiles au sein de chaque plateforme
- Découpage : 80 % entraînement / 20 % test stratifié, validation croisée 5 plis sur l'entraînement

| Modèle | Accuracy | F1 macro | ROC-AUC (OvR) | F1 CV (moy. ± écart-type) |
| --- | --- | --- | --- | --- |
{rows}

Modèle exporté : **XGBoost** (explications SHAP natives par prédiction).

## Variables les plus influentes (|SHAP| moyen)

| Variable | Importance |
| --- | --- |
""" + "\n".join(f"| {FEATURE_LABELS[k]} | {v} |" for k, v in meta["top_features"].items()) + "\n"
    if figures:
        report += "\n" + "\n".join(f"![{f}]({f})" for f in figures) + "\n"
    (REPORT_DIR / "engagement_report.md").write_text(report, encoding="utf-8")
    print(f"Modèle → {MODEL_DIR / 'engagement_model.json'}\nRapport → {REPORT_DIR / 'engagement_report.md'}")


if __name__ == "__main__":
    main()
