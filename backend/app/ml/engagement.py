"""Prédiction du niveau d'engagement d'une publication (IA-7).

Deux modèles :
- Instagram : modèle entraîné sur 6 740 posts Instagram réels (Kaggle), validé sur des comptes
  jamais vus (AUC 0,58, p < 0,01). TF-IDF du texte + forme + type de média, régression logistique.
  Inférence en numpy à partir d'un export JSON (aucune dépendance à la version de scikit-learn).
  Explications : contributions linéaires exactes des variables et des mots.
- Autres plateformes : modèle XGBoost fondé sur des règles marketing générales (données simulées),
  explications SHAP. Estimation indicative, non validée sur données réelles.
"""
import json
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.ml.features import FEATURE_LABELS, FEATURE_NAMES, extract_features

MODEL_PATH = Path(__file__).parent / "engagement_model.json"
REAL_PATH = Path(__file__).parent / "engagement_real.json"
_TOKEN = re.compile(r"(?u)\b\w\w+\b")  # même découpage que TfidfVectorizer
MEDIA_LABELS = {"is_video": "Vidéo", "multiple_images": "Carrousel de photos"}
META_PATH = Path(__file__).parent / "engagement_meta.json"
LABELS_FR = {"faible": "Faible", "moyen": "Moyen", "eleve": "Élevé"}


@lru_cache
def _load():
    if not MODEL_PATH.exists():
        return None, None
    import xgboost as xgb

    booster = xgb.Booster()
    booster.load_model(MODEL_PATH)
    meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else {}
    return booster, meta


@lru_cache
def _load_real() -> dict | None:
    if not REAL_PATH.exists():
        return None
    m = json.loads(REAL_PATH.read_text(encoding="utf-8"))
    m["coef"] = np.array(m["coef"], dtype=np.float64)
    m["intercept"] = np.array(m["intercept"], dtype=np.float64)
    m["idf"] = np.array(m["idf"], dtype=np.float64)
    m["num_mean"] = np.array(m["num_mean"], dtype=np.float64)
    m["num_scale"] = np.array(m["num_scale"], dtype=np.float64)
    m["terms"] = {i: t for t, i in m["vocabulary"].items()}
    return m


def _tfidf(text: str, m: dict) -> dict[int, float]:
    tokens = _TOKEN.findall(text.lower())
    lo, hi = m["ngram_range"]
    counts: dict[int, int] = {}
    for n in range(lo, hi + 1):
        for i in range(len(tokens) - n + 1):
            idx = m["vocabulary"].get(" ".join(tokens[i : i + n]))
            if idx is not None:
                counts[idx] = counts.get(idx, 0) + 1
    vec = {i: (1 + math.log(c)) * m["idf"][i] for i, c in counts.items()}  # sublinear_tf
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {i: v / norm for i, v in vec.items()}


def _predict_real(m: dict, text: str, hour: int, weekday: int, hook: str, is_video: bool,
                  carousel: bool) -> dict:
    feats = extract_features(text, "instagram", hour, weekday, hook)
    feats["is_video"], feats["multiple_images"] = float(is_video), float(carousel)
    num = (np.array([feats[c] for c in m["num_columns"]]) - m["num_mean"]) / m["num_scale"]
    tf = _tfidf(text, m)
    n_txt = len(m["idf"])
    W = m["coef"]
    logits = m["intercept"] + W[:, n_txt:] @ num
    for i, v in tf.items():
        logits += W[:, i] * v
    proba = np.exp(logits - logits.max())
    proba /= proba.sum()
    best = int(np.argmax(proba))

    # Contribution de chaque variable à la classe « élevé », relative aux autres classes
    rel = W[2] - W.mean(axis=0)
    items = []
    for j, col in enumerate(m["num_columns"]):
        items.append((rel[n_txt + j] * num[j], col, feats[col]))
    for i, v in tf.items():
        items.append((rel[i] * v, f"mot:{m['terms'][i]}", v))
    factors = []
    for impact, name, value in sorted(items, key=lambda t: -abs(t[0]))[:5]:
        if abs(impact) < 0.03:
            continue
        if name.startswith("mot:"):
            desc = f"Expression « {name[4:]} »"
        elif name in MEDIA_LABELS:
            desc = f"{MEDIA_LABELS[name]} : {'oui' if value else 'non'}"
        else:
            desc = _describe(name, value)
        factors.append({"feature": name, "description": desc, "impact": round(float(impact), 3),
                        "effect": "positif" if impact > 0 else "négatif"})
    return {
        "label": m["classes"][best],
        "label_fr": LABELS_FR[m["classes"][best]],
        "probabilities": {lab: round(float(p), 3) for lab, p in zip(m["classes"], proba)},
        "factors": factors,
        "synthetic_model": False,
        "validated": True,
        "model_note": "Modèle entraîné sur 6 740 posts Instagram réels et validé sur des comptes inconnus "
                      "(AUC 0,58) : un signal réel mais modeste, à utiliser comme tendance.",
    }


def model_info() -> dict | None:
    _, meta = _load()
    return meta


def _describe(name: str, value: float) -> str:
    label = FEATURE_LABELS[name]
    if name.startswith(("has_", "is_", "platform_")):
        return f"{label} : {'oui' if value else 'non'}"
    if name == "hour":
        return f"{label} : {int(value)} h"
    if name == "upper_ratio":
        return f"{label} : {round(value * 100)} %"
    return f"{label} : {int(value)}"


def predict(text: str, platform: str, hour: int = 19, weekday: int = 2, hook: str = "",
            is_video: bool = False, carousel: bool = False) -> dict | None:
    """Renvoie {label, label_fr, probabilities, factors[], model_note} ou None sans modèle."""
    real = _load_real()
    if platform == "instagram" and real is not None:
        return _predict_real(real, text, hour, weekday, hook, is_video, carousel)
    booster, meta = _load()
    if booster is None:
        return None
    import xgboost as xgb

    feats = extract_features(text, platform, hour, weekday, hook)
    row = np.array([[feats[n] for n in FEATURE_NAMES]], dtype=np.float32)
    dm = xgb.DMatrix(row, feature_names=FEATURE_NAMES)
    proba = booster.predict(dm)[0]
    labels = meta.get("labels", ["faible", "moyen", "eleve"])
    best = int(np.argmax(proba))

    # Contributions SHAP vers la classe « élevé » : ce qui pousse l'engagement vers le haut ou le bas
    contribs = booster.predict(dm, pred_contribs=True)[0]
    high = contribs[len(labels) - 1][:-1] if contribs.ndim == 2 else contribs[:-1]
    order = np.argsort(-np.abs(high))
    factors = []
    for idx in order[:5]:
        name = FEATURE_NAMES[idx]
        if abs(high[idx]) < 0.02 or (name.startswith("platform_") and not feats[name]):
            continue
        factors.append({
            "feature": name,
            "description": _describe(name, feats[name]),
            "impact": round(float(high[idx]), 3),
            "effect": "positif" if high[idx] > 0 else "négatif",
        })
    return {
        "label": labels[best],
        "label_fr": LABELS_FR.get(labels[best], labels[best]),
        "probabilities": {lab: round(float(p), 3) for lab, p in zip(labels, proba)},
        "factors": factors,
        "synthetic_model": bool(meta.get("synthetic_data")),
        "validated": False,
        "model_note": "Estimation indicative fondée sur des règles marketing générales, non validée sur "
                      "des données réelles pour cette plateforme : à utiliser comme repère.",
    }
