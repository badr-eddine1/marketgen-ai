"""Apprentissage des préférences de l'utilisateur (IA-6).

Deux signaux, déjà enregistrés par l'application :
- les retouches : première version générée (source « ia ») comparée à la dernière version modifiée
  par l'utilisateur (source « utilisateur ») ;
- les choix : variante retenue comparée aux variantes écartées d'une même génération.

On en déduit quelques règles lisibles (longueur, emojis, hashtags, questions, mots évités), ajoutées
au prompt des générations suivantes et affichées à l'utilisateur. Rien n'est déduit en dessous de
MIN_SIGNALS observations, pour ne pas généraliser à partir d'un cas isolé.
"""
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.generator import extract_json
from app.ai.platforms import MarketingContent
from app.models import Content, ContentVersion, GenerationLog

MIN_SIGNALS = 3
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
_WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)
_STOP = set("""avec dans pour vous votre vos nous notre nos cette sont plus tout tous toute toutes
être avoir fait faire leur leurs mais comme aussi très bien sans chez entre depuis encore that this with
your have from what will there their about""".split())


@dataclass
class Style:
    length: int
    emojis: int
    hashtags: int
    question: bool
    words: Counter


def _style(body: dict) -> Style | None:
    try:
        c = MarketingContent.model_validate(body)
    except Exception:  # noqa: BLE001 — un corps ancien ou incomplet est simplement ignoré
        return None
    text = f"{c.hook}\n{c.text}\n{c.cta}"
    words = Counter(w.lower() for w in _WORD.findall(text) if w.lower() not in _STOP)
    return Style(len(text), len(_EMOJI.findall(text)), len(c.hashtags), "?" in text or "؟" in text, words)


@dataclass
class LearnedPreferences:
    n_edits: int = 0
    n_choices: int = 0
    rules: list[str] = field(default_factory=list)

    @property
    def n_signals(self) -> int:
        return self.n_edits + self.n_choices


def _edit_pairs(db: Session, profile_id: int, limit: int) -> list[tuple[Style, Style]]:
    pairs = []
    contents = db.scalars(select(Content).where(Content.profile_id == profile_id)
                          .order_by(Content.updated_at.desc()).limit(limit * 3)).all()
    for content in contents:
        versions = sorted(content.versions, key=lambda v: (v.created_at, v.id))
        first_ai = next((v for v in versions if v.source == "ia"), None)
        last_user = next((v for v in reversed(versions) if v.source == "utilisateur"), None)
        if first_ai and last_user:
            a, b = _style(first_ai.body), _style(last_user.body)
            if a and b:
                pairs.append((a, b))
        if len(pairs) >= limit:
            break
    return pairs


def _choice_pairs(db: Session, profile_id: int, limit: int) -> list[tuple[Style, list[Style]]]:
    """(variante choisie, variantes écartées) pour les générations où l'utilisateur a choisi."""
    logs = db.scalars(select(GenerationLog).where(
        GenerationLog.profile_id == profile_id, GenerationLog.selected_variant.is_not(None),
        GenerationLog.kind == "generation").order_by(GenerationLog.id.desc()).limit(limit)).all()
    pairs = []
    for log in logs:
        try:
            items = extract_json(log.response or "").get("variants") or []
        except Exception:  # noqa: BLE001
            continue
        styles = [_style(item) for item in items]
        if log.selected_variant is None or not 0 <= log.selected_variant < len(styles) or len(styles) < 2:
            continue
        chosen = styles[log.selected_variant]
        others = [s for i, s in enumerate(styles) if i != log.selected_variant and s]
        if chosen and others:
            pairs.append((chosen, others))
    return pairs


def learn(db: Session, profile_id: int, limit: int = 30) -> LearnedPreferences:
    edits = _edit_pairs(db, profile_id, limit)
    choices = _choice_pairs(db, profile_id, limit)
    prefs = LearnedPreferences(n_edits=len(edits), n_choices=len(choices))
    if prefs.n_signals < MIN_SIGNALS:
        return prefs

    # Les retouches sont un signal explicite : dès qu'il y en a deux, elles priment sur les choix
    # (choisir la « moins mauvaise » de trois variantes dit peu de chose sur le style voulu).
    def signal(from_edits: list, from_choices: list) -> list:
        return from_edits if len(from_edits) >= 2 else from_edits + from_choices

    ratios = signal([a.length / max(b.length, 1) for b, a in edits],
                    [c.length / max(statistics.fmean(o.length for o in others), 1) for c, others in choices])
    d_emoji = signal([a.emojis - b.emojis for b, a in edits],
                     [c.emojis - statistics.fmean(o.emojis for o in others) for c, others in choices])
    d_tags = signal([a.hashtags - b.hashtags for b, a in edits],
                    [c.hashtags - statistics.fmean(o.hashtags for o in others) for c, others in choices])
    q_added = signal([a.question and not b.question for b, a in edits],
                     [c.question and not any(o.question for o in others) for c, others in choices])

    ratio = statistics.median(ratios)
    if ratio <= 0.85:
        prefs.rules.append(f"Préfère des textes plus courts (environ {round((1 - ratio) * 100)} % de moins).")
    elif ratio >= 1.15:
        prefs.rules.append(f"Préfère des textes plus développés (environ {round((ratio - 1) * 100)} % de plus).")
    emoji = statistics.fmean(d_emoji)
    if emoji <= -1:
        prefs.rules.append("Utilise moins d'emojis que ce que l'IA propose.")
    elif emoji >= 1:
        prefs.rules.append("Aime ajouter des emojis.")
    tags = statistics.fmean(d_tags)
    if tags <= -2:
        prefs.rules.append("Garde moins de hashtags.")
    elif tags >= 2:
        prefs.rules.append("Ajoute davantage de hashtags.")
    if sum(q_added) / len(q_added) >= 0.5:
        prefs.rules.append("Aime interpeller la communauté par une question.")

    removed = Counter()
    for before, after in edits:
        for word in before.words:
            if word not in after.words:
                removed[word] += 1
    avoided = [w for w, n in removed.most_common(5) if n >= 2]
    if avoided:
        prefs.rules.append("Supprime souvent ces mots : " + ", ".join(avoided) + ".")
    return prefs
