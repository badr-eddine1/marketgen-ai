"""Étude utilisateurs : passations, contenus à noter à l'aveugle et calcul des critères 8.5."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm import get_provider
from app.database import get_db
from app.deps import get_current_user
from app.models import BusinessProfile, Content, StudySession, User
from app.services import owned_profile
from app.study import SUS_ITEMS, report_markdown, summarize, sus_score

router = APIRouter(prefix="/study", tags=["Étude utilisateurs"])
SAMPLE_SIZE = 8


class Rating(BaseModel):
    content_id: int
    rating: int = Field(ge=1, le=5)


class StudyIn(BaseModel):
    profile_id: int
    tester: str = Field(min_length=1, max_length=80)
    tool_first: bool = False
    time_without_s: float | None = Field(default=None, gt=0)
    time_with_s: float | None = Field(default=None, gt=0)
    text_without: str = ""
    text_with: str = ""
    ratings: list[Rating] = []
    sus: list[int] = []
    comment: str = ""

    @field_validator("sus")
    @classmethod
    def _sus(cls, v: list[int]) -> list[int]:
        if v and (len(v) != 10 or any(not 1 <= a <= 5 for a in v)):
            raise ValueError("Le questionnaire SUS attend 10 réponses de 1 à 5")
        return v


class StudyOut(BaseModel):
    id: int
    tester: str
    tool_first: bool
    time_without_s: float | None
    time_with_s: float | None
    n_ratings: int
    sus_score: float | None
    comment: str
    created_at: datetime


def sample_contents(db: Session, profile_id: int, n: int = SAMPLE_SIZE) -> list[Content]:
    """Même échantillon pour tous les testeurs : n contenus notés par le juge, répartis sur toute l'échelle."""
    scored = list(db.scalars(select(Content).where(Content.profile_id == profile_id,
                                                   Content.quality_score.is_not(None))
                             .order_by(Content.quality_score, Content.id)))
    if len(scored) <= n:
        return scored
    step = (len(scored) - 1) / (n - 1)
    return [scored[round(i * step)] for i in range(n)]


def _sessions(db: Session, user: User, profile_id: int) -> list[StudySession]:
    return list(db.scalars(select(StudySession).where(StudySession.user_id == user.id,
                                                      StudySession.profile_id == profile_id)
                           .order_by(StudySession.id)))


def _summary(db: Session, sessions: list[StudySession]) -> dict:
    ids = {r["content_id"] for s in sessions for r in s.ratings or []}
    scores = {c.id: c.quality_score for c in db.scalars(select(Content).where(Content.id.in_(ids)))
              if c.quality_score is not None} if ids else {}
    return summarize([{"time_without_s": s.time_without_s, "time_with_s": s.time_with_s,
                       "ratings": s.ratings, "sus": s.sus} for s in sessions], scores)


@router.get("/setup")
def setup(profile_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Consigne de la tâche, contenus à noter (sans leur score) et ordre des tâches pour le prochain testeur."""
    profile = owned_profile(db, user, profile_id)
    product = profile.products[0] if profile.products else None
    brief = (f"Rédige un post Instagram pour vendre « {product.name} » de la marque {profile.name}"
             + (f" ({product.price:g} {product.currency})" if product and product.price else "")
             + " : une accroche, un texte court, un appel à l'action et quelques hashtags."
             if product else
             f"Rédige un post Instagram de vente pour la marque {profile.name} : une accroche, un texte court, "
             "un appel à l'action et quelques hashtags.")
    contents = sample_contents(db, profile.id)
    return {
        "brief": brief,
        "tool_first": len(_sessions(db, user, profile.id)) % 2 == 1,
        "sus_items": SUS_ITEMS,
        "contents": [{"id": c.id, "platform": c.platform, "language": c.language, "type": c.type, "body": c.body}
                     for c in contents],
        "min_contents": SAMPLE_SIZE,
    }


@router.post("/sessions", response_model=StudyOut, status_code=status.HTTP_201_CREATED)
def create_session(data: StudyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_profile(db, user, data.profile_id)
    allowed = {c.id for c in sample_contents(db, data.profile_id)}
    if any(r.content_id not in allowed for r in data.ratings):
        raise HTTPException(status_code=422, detail="Contenu noté hors de l'échantillon de l'étude")
    session = StudySession(user_id=user.id, **data.model_dump(exclude={"ratings"}),
                           ratings=[r.model_dump() for r in data.ratings])
    db.add(session)
    db.commit()
    db.refresh(session)
    return _out(session)


def _out(s: StudySession) -> StudyOut:
    return StudyOut(id=s.id, tester=s.tester, tool_first=s.tool_first, time_without_s=s.time_without_s,
                    time_with_s=s.time_with_s, n_ratings=len(s.ratings or []), sus_score=sus_score(s.sus or []),
                    comment=s.comment, created_at=s.created_at)


@router.get("/sessions", response_model=list[StudyOut])
def list_sessions(profile_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_profile(db, user, profile_id)
    return [_out(s) for s in _sessions(db, user, profile_id)]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.get(StudySession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Passation introuvable")
    db.delete(session)
    db.commit()


@router.get("/summary")
def summary(profile_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_profile(db, user, profile_id)
    return _summary(db, _sessions(db, user, profile_id))


@router.get("/report.md")
def report(profile_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile: BusinessProfile = owned_profile(db, user, profile_id)
    text = report_markdown(_summary(db, _sessions(db, user, profile_id)), profile.name, get_provider().model)
    return Response(text, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="etude_utilisateurs.md"'})
