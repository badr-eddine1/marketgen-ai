"""Génère un jeu de données SIMULÉ de publications avec un taux d'engagement.

⚠️ Données synthétiques : l'engagement est produit par une fonction latente qui encode des
hypothèses courantes du marketing des réseaux sociaux (longueur idéale par plateforme, nombre de
hashtags raisonnable, soirée et midi plus favorables, questions et appels à l'action bénéfiques,
excès d'emojis/majuscules pénalisants), avec un bruit important et des interactions.
Il sert à construire et valider le pipeline ML de bout en bout. Pour un modèle fiable, réentraîner
sur des données réelles :  python ml/train_engagement.py --csv chemin/vers/vos_posts.csv

Usage : python ml/make_dataset.py [--n 6000] [--out ml/data/posts_synthetic.csv]
"""
import argparse
import random
from pathlib import Path

import numpy as np
import pandas as pd

HOOKS = {
    "fr": ["Nouveau chez nous", "Et si vous essayiez", "Le secret de nos clients", "Offre spéciale",
           "Découvrez notre collection", "Vous l'attendiez", "Coup de cœur de la semaine", "Fait main au Maroc"],
    "darija": ["جديد عندنا", "شفتو هادشي", "عرض خاص", "السر ديالنا", "تخفيضات", "وصل أخيرا"],
    "darija_latin": ["Jdid 3ndna", "Chefto hadchi", "3ard khass", "Promo daba", "Wsel akhiran"],
    "en": ["New in store", "What if you tried", "Our customers' secret", "Special offer", "Just landed"],
}
BODY = {
    "fr": ["Une qualité artisanale pensée pour votre quotidien.", "Livraison partout au Maroc.",
           "Des matières naturelles, sélectionnées avec soin.", "Disponible en plusieurs couleurs.",
           "Notre équipe vous conseille du lundi au samedi.", "Chaque pièce est unique."],
    "darija": ["جودة عالية وثمن مناسب.", "التوصيل لجميع المدن.", "مصنوع باليد فالمغرب.", "كاين بزاف ديال الألوان."],
    "darija_latin": ["Jawda 3alya w taman mnasb.", "Livraison l ga3 lmdon.", "Msnou3 bliyed f lmaghrib."],
    "en": ["Handcrafted quality for everyday life.", "Free shipping nationwide.", "Each piece is unique."],
}
CTAS = {
    "fr": ["Commandez maintenant, lien en bio", "Écrivez-nous en DM", "Réservez le vôtre"],
    "darija": ["طلبو دابا", "صيفطو لينا ميساج"],
    "darija_latin": ["Tlbo daba", "Sifto lina message"],
    "en": ["Order now, link in bio", "DM us", "Shop now"],
}
QUESTIONS = {"fr": "Vous préférez lequel ?", "darija": "شنو عجبكم؟", "darija_latin": "Chno 3jbkom?",
             "en": "Which one do you prefer?"}
EMOJIS = ["✨", "🔥", "👉", "💛", "🇲🇦", "😍", "🎁", "👇", "💬", "🌿"]
TAGS = ["#Maroc", "#MadeInMorocco", "#Marrakech", "#Casablanca", "#Promo", "#Artisanat", "#Deco",
        "#Mode", "#Nouveaute", "#ShopLocal", "#Tendance", "#Lifestyle", "#Qualite", "#Cadeau",
        "#Handmade", "#Business", "#Design", "#Inspiration", "#Style", "#Fashion", "#Home", "#Gift"]
IDEAL_LEN = {"instagram": (125, 600), "facebook": (60, 400), "linkedin": (500, 1300), "tiktok": (40, 250)}
IDEAL_TAGS = {"instagram": (5, 12), "facebook": (0, 3), "linkedin": (3, 5), "tiktok": (3, 6)}
BASE_RATE = {"instagram": 0.035, "facebook": 0.012, "linkedin": 0.025, "tiktok": 0.05}


def band(value: float, lo: float, hi: float, width: float) -> float:
    """1 dans [lo, hi], décroissance gaussienne à l'extérieur."""
    if lo <= value <= hi:
        return 1.0
    gap = lo - value if value < lo else value - hi
    return float(np.exp(-((gap / width) ** 2)))


def make_post(rng: random.Random, nrng: np.random.Generator) -> dict:
    platform = rng.choices(list(IDEAL_LEN), weights=[0.4, 0.3, 0.15, 0.15])[0]
    lang = rng.choices(list(HOOKS), weights=[0.5, 0.2, 0.15, 0.15])[0]
    parts = [rng.choice(HOOKS[lang]) + rng.choice(["", " !", " :", "…"])]
    n_body = rng.choice([0, 1, 2, 3, 4, 6, 9]) if platform != "linkedin" else rng.choice([2, 4, 6, 9, 12])
    parts += [rng.choice(BODY[lang]) for _ in range(n_body)]
    has_q = rng.random() < 0.3
    if has_q:
        parts.append(QUESTIONS[lang])
    has_cta = rng.random() < 0.6
    if has_cta:
        parts.append(rng.choice(CTAS[lang]))
    if rng.random() < 0.25:
        parts.append(f"{rng.choice([99, 149, 250, 390, 1200])} DH")
    text = "\n".join(parts)
    n_emoji = rng.choice([0, 0, 1, 2, 3, 4, 6, 10])
    for _ in range(n_emoji):
        text = text.replace("\n", f" {rng.choice(EMOJIS)}\n", 1) if "\n" in text and rng.random() < 0.5 \
            else text + " " + rng.choice(EMOJIS)
    if rng.random() < 0.08:
        text = text.upper()
    n_tags = rng.choice([0, 0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25])
    tags = rng.sample(TAGS, k=min(n_tags, len(TAGS)))
    if tags:
        text += "\n\n" + " ".join(tags)
    hour = int(np.clip(nrng.normal(15, 5), 0, 23))
    weekday = rng.randint(0, 6)

    # ---- fonction latente d'engagement (hypothèses + interactions + bruit) ----
    length = len(text)
    lo, hi = IDEAL_LEN[platform]
    t_lo, t_hi = IDEAL_TAGS[platform]
    score = 0.0
    score += 0.55 * band(length, lo, hi, (hi - lo) * 0.8)
    score += 0.35 * band(len(tags), t_lo, t_hi, 4)
    score += 0.30 * (18 <= hour <= 22) + 0.15 * (12 <= hour <= 13) - 0.35 * (hour < 7)
    score += 0.10 * (weekday >= 5) * (platform in ("instagram", "tiktok")) - 0.2 * (weekday >= 5) * (platform == "linkedin")
    score += 0.25 * has_q * (platform != "linkedin") + 0.25 * has_cta
    score += 0.12 * min(n_emoji, 4) / 4 - 0.25 * (n_emoji > 6) - 0.15 * (n_emoji > 1) * (platform == "linkedin")
    score -= 0.4 * text.isupper()
    score += 0.1 * ("DH" in text) * (platform == "facebook")
    rate = BASE_RATE[platform] * float(np.exp(score + nrng.normal(0, 0.28)))
    return {"text": text, "platform": platform, "language": lang, "hour": hour, "weekday": weekday,
            "engagement_rate": round(rate, 5)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=6000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=str(Path(__file__).parent / "data" / "posts_synthetic.csv"))
    args = parser.parse_args()
    rng, nrng = random.Random(args.seed), np.random.default_rng(args.seed)
    df = pd.DataFrame([make_post(rng, nrng) for _ in range(args.n)])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"{len(df)} publications simulées → {args.out}")
    print(df.groupby("platform")["engagement_rate"].describe().round(4))


if __name__ == "__main__":
    main()
