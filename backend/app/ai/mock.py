"""Réponses simulées du fournisseur `mock` (aucune clé API requise).

Chaque fonction renvoie le JSON qu'un vrai LLM produirait pour la même tâche, ce qui permet de
développer et tester toute l'application hors ligne.
"""
import json
import random
from datetime import date, timedelta

from app.ai.platforms import PLATFORMS

HOOKS = {
    "fr": ["✨ Et si {p} changeait votre quotidien ?", "🔥 Nouveau chez {b} : {p} !",
           "Vous l'attendiez… {p} est enfin là 👀", "💡 Le secret de nos clients ? {p}."],
    "en": ["✨ What if {p} changed your day?", "🔥 New at {b}: {p}!",
           "You've been waiting… {p} is here 👀", "💡 Our customers' secret? {p}."],
    "ar": ["✨ اكتشفوا {p} من {b}", "🔥 جديد {b}: {p}!", "💡 سر عملائنا؟ {p}.", "👀 وصل أخيرا {p}"],
    "darija": ["✨ شفتو {p} الجديد ديال {b}؟", "🔥 جديد {b}: {p}!", "👀 وصل {p} أخيرا!", "💡 السر ديالنا؟ {p}"],
    "darija_latin": ["✨ Chefto {p} jdid dyal {b}?", "🔥 Jdid {b}: {p}!", "👀 Wsel {p} akhiran!",
                     "💡 Sser dyalna? {p}"],
}
BODIES = {
    "fr": "Chez {b}, on a pensé {p} pour vous simplifier la vie. {f}Qualité, confiance et "
          "proximité : c'est notre promesse depuis le premier jour.",
    "en": "At {b}, we designed {p} to make your life easier. {f}Quality, trust and care: "
          "that's our promise since day one.",
    "ar": "في {b}، صممنا {p} لتسهيل حياتكم. {f}الجودة والثقة والقرب: هذا وعدنا منذ اليوم الأول.",
    "darija": "ف {b}، وجدنا ليكم {p} باش نسهلو عليكم الحياة. {f}الجودة والثقة: هادا هو الوعد ديالنا.",
    "darija_latin": "F {b}, wjjedna likom {p} bach nshlo 3likom l7ayat. {f}Jawda w tiqa: hada "
                    "howa lwa3d dyalna.",
}
CTAS = {
    "fr": ["Commandez dès maintenant 👉 lien en bio", "Écrivez-nous en DM pour en savoir plus 💬",
           "Dites-nous en commentaire ce que vous en pensez 👇"],
    "en": ["Order now 👉 link in bio", "DM us to learn more 💬", "Tell us what you think below 👇"],
    "ar": ["اطلبوا الآن 👈 الرابط في البايو", "راسلونا للمزيد 💬", "شاركونا رأيكم في التعليقات 👇"],
    "darija": ["طلبو دابا 👈 اللينك فالبايو", "صيفطو لينا ميساج 💬", "قولو لينا رأيكم فالكومونتير 👇"],
    "darija_latin": ["Tlbo daba 👉 lien f bio", "Sifto lina message 💬", "Goulou lina ra2ykom f commentaire 👇"],
}


def mock_variants(ctx) -> str:
    lang = ctx.language if ctx.language in HOOKS else "fr"
    rules = PLATFORMS[ctx.platform]
    brand = ctx.brand_name
    product = (ctx.product or {}).get("name") or brand
    feats = (ctx.product or {}).get("features") or []
    feat_txt = (", ".join(feats[:3]) + ". ") if feats else ""
    base_tags = ["#" + brand.replace(" ", ""), "#Maroc", "#Morocco",
                 "#" + (ctx.sector or "Shopping").replace(" ", ""), "#MadeInMorocco", "#Nouveaute", "#Promo",
                 "#ShopLocal", "#Qualite", "#Marrakech", "#Casablanca", "#Tendance", "#Lifestyle",
                 "#Inspiration", "#Business"]
    rng = random.Random(f"{brand}{product}{ctx.platform}{ctx.content_type}{ctx.instructions}{ctx.previous}")
    short = "court" in (ctx.instructions or "").lower() or "short" in (ctx.instructions or "").lower()
    variants = []
    for i in range(ctx.variants):
        hook = HOOKS[lang][(i + rng.randint(0, 3)) % len(HOOKS[lang])].format(p=product, b=brand)
        body = BODIES[lang].format(p=product, b=brand, f=feat_txt)
        cta = CTAS[lang][i % len(CTAS[lang])]
        if ctx.content_type == "slogan":
            text = f"{product}, {['la qualité qui vous ressemble', 'le choix évident', 'simplement mieux'][i % 3]}."
        elif ctx.content_type == "legende" or short:
            text = hook
        else:
            text = f"{hook}\n\n{body}"
            if ctx.platform == "linkedin":
                text += ("\n\nNous sommes fiers d'accompagner nos clients avec exigence et transparence. "
                         "Chaque pièce est sélectionnée avec soin, et chaque retour nous aide à progresser.")
        n_tags = rng.randint(*rules.hashtags) if rules.hashtags[1] else 0
        scenes = []
        if ctx.content_type == "script":
            scenes = [
                {"duration_s": 3, "visual": f"Gros plan sur {product}", "voiceover": hook},
                {"duration_s": 8, "visual": "Démonstration en situation réelle", "voiceover": body[:120]},
                {"duration_s": 4, "visual": f"Logo {brand} + texte à l'écran", "voiceover": cta},
            ]
        variants.append({
            "hook": hook,
            "text": text,
            "cta": cta,
            "hashtags": rng.sample(base_tags, k=min(n_tags, len(base_tags))),
            "image_prompt": f"Professional product photo of {product}, warm natural light, "
                            f"moroccan lifestyle setting, {rules.image_ratio} format",
            "scenes": scenes,
        })
    return json.dumps({"variants": variants}, ensure_ascii=False)


def mock_judge(variants: list[dict]) -> str:
    """Notes simulées, dérivées de caractéristiques simples du texte."""
    results = []
    for i, v in enumerate(variants):
        text = v.get("text", "")
        rng = random.Random(text)
        has_cta = bool(v.get("cta"))
        base = 6.5 + min(len(text), 400) / 200
        results.append({
            "index": i,
            "ton": round(min(10, base + rng.uniform(-0.5, 1)), 1),
            "clarte": round(min(10, base + rng.uniform(-1, 1)), 1),
            "pertinence_cible": round(min(10, base + rng.uniform(-1, 0.8)), 1),
            "coherence_marque": round(min(10, base + rng.uniform(-0.8, 0.8)), 1),
            "suggestion": "Ajoutez un détail concret (prix, délai, bénéfice chiffré) pour renforcer le message."
            if has_cta else "Ajoutez un appel à l'action clair à la fin.",
        })
    return json.dumps({"evaluations": results}, ensure_ascii=False)


def mock_plan(*, brand: str, goal: str, start: date, days: int, platforms: list[str],
              posts_per_week: int, product_names: list[str]) -> str:
    themes = [
        ("teaser", "Créer l'attente : montrer un détail sans tout révéler", "notoriete", "post"),
        ("annonce", "Annonce officielle et présentation des bénéfices", "lancement", "post"),
        ("coulisses", "Les coulisses : savoir-faire et fabrication", "engagement", "script"),
        ("temoignage", "Mettre en avant l'expérience d'un client type", "engagement", "post"),
        ("offre", "Offre limitée pour déclencher l'achat", "promotion", "post"),
        ("question", "Question à la communauté pour susciter les commentaires", "engagement", "legende"),
        ("rappel", "Dernier rappel avant la fin de l'offre", "vente", "post"),
    ]
    total = max(1, round(days / 7 * posts_per_week))
    step = max(1, days // total)
    items = []
    for n in range(total):
        key, angle, objective, ctype = themes[n % len(themes)]
        platform = platforms[n % len(platforms)]
        items.append({
            "day_offset": min(days - 1, n * step),
            "time": ["19:00", "12:30", "20:30", "18:00"][n % 4],
            "platform": platform,
            "content_type": ctype if not (ctype == "script" and platform == "linkedin") else "post",
            "objective": objective,
            "theme": f"{key.capitalize()} — {product_names[n % len(product_names)] if product_names else brand}",
            "angle": angle,
        })
    return json.dumps({
        "name": f"{brand} — " + (goal if len(goal) <= 50 else goal[:50].rsplit(" ", 1)[0] + "…"),
        "summary": f"Campagne de {days} jours sur {', '.join(platforms)} : montée en puissance (teaser), "
                   "annonce, preuves sociales puis offre limitée pour convertir.",
        "items": items,
    }, ensure_ascii=False)


def default_start() -> date:
    return date.today() + timedelta(days=1)
