"""RAG sur l'identité de marque (IA-3).

Pipeline : import (texte, URL, PDF) → nettoyage → découpage en extraits → embeddings → stockage.
À la génération : recherche des extraits les plus proches de la demande (similarité cosinus),
injectés dans le prompt comme références de style et d'informations.
"""
import io
import re
from dataclasses import dataclass

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import Embedder, get_embedder
from app.config import get_settings
from app.models import BrandChunk, BrandDocument

MAX_DOC_CHARS = 200_000


class IngestError(Exception):
    pass


def clean_text(text: str) -> str:
    text = text.replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    """Découpe en extraits d'environ `max_chars` en respectant paragraphes puis phrases."""
    text = clean_text(text)
    if not text:
        return []
    units: list[str] = []
    for para in text.split("\n\n"):
        para = para.strip()
        if len(para) <= max_chars:
            units.append(para)
        else:
            units += [s.strip() for s in re.split(r"(?<=[.!?؟…])\s+", para) if s.strip()]

    chunks: list[str] = []
    current = ""
    for unit in units:
        while len(unit) > max_chars:  # phrase géante : coupe brute
            chunks.append(unit[:max_chars])
            unit = unit[max_chars - overlap :]
        if current and len(current) + len(unit) + 2 > max_chars:
            chunks.append(current)
            tail = current[-overlap:]
            current = (tail[tail.find(" ") + 1 :] if " " in tail else "") + "\n" + unit
        else:
            current = f"{current}\n\n{unit}" if current else unit
    if current.strip():
        chunks.append(current.strip())
    return [c.strip() for c in chunks if len(c.strip()) >= 20]


# Agent identifié avec un lien de contact, comme le demandent de nombreux sites (dont Wikipédia),
# qui refusent les requêtes anonymes de scripts.
FETCH_HEADERS = {
    "User-Agent": "MarketGenAI/1.0 (+https://github.com/badr-eddine1/marketgen-ai; brand importer) httpx",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr,ar;q=0.9,en;q=0.8",
}


def text_from_url(url: str) -> tuple[str, str]:
    """Télécharge une page web et en extrait le texte lisible. Renvoie (titre, texte)."""
    from bs4 import BeautifulSoup

    if not re.match(r"^https?://", url):
        raise IngestError("L'URL doit commencer par http:// ou https://")
    try:
        resp = httpx.get(url, timeout=20, follow_redirects=True, headers=FETCH_HEADERS)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code in (401, 403, 429):
            raise IngestError(
                f"Le site refuse l'accès automatique à cette page (erreur {code}). Copiez son texte et "
                "collez-le dans l'onglet « Texte / anciens posts »."
            ) from exc
        raise IngestError(f"Impossible de lire la page (erreur {code}).") from exc
    except httpx.HTTPError as exc:
        raise IngestError(f"Impossible de joindre la page : {exc}") from exc
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "form", "iframe"]):
        tag.decompose()
    title = (soup.title.string or "").strip() if soup.title else url
    meta = soup.find("meta", attrs={"name": "description"})
    parts = [meta["content"]] if meta and meta.get("content") else []
    for el in soup.find_all(["h1", "h2", "h3", "p", "li"]):
        txt = el.get_text(" ", strip=True)
        if len(txt) >= 25:
            parts.append(txt)
    text = "\n\n".join(dict.fromkeys(parts))  # dédoublonne en gardant l'ordre
    if len(text) < 50:
        raise IngestError("Aucun texte exploitable trouvé sur cette page.")
    return title[:250], text[:MAX_DOC_CHARS]


def text_from_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # pypdf lève des exceptions variées sur les PDF corrompus
        raise IngestError(f"PDF illisible : {exc}") from exc
    if len(text.strip()) < 50:
        raise IngestError("Le PDF ne contient pas de texte extractible (scan ?).")
    return text[:MAX_DOC_CHARS]


def index_document(db: Session, doc: BrandDocument, embedder: Embedder | None = None) -> int:
    embedder = embedder or get_embedder()
    pieces = chunk_text(doc.raw_text)
    if not pieces:
        raise IngestError("Le texte est trop court pour être indexé.")
    vectors = embedder.embed(pieces)
    doc.chunks.clear()
    for i, (piece, vec) in enumerate(zip(pieces, vectors)):
        doc.chunks.append(BrandChunk(
            profile_id=doc.profile_id, position=i, text=piece,
            embedding=[round(float(x), 5) for x in vec], embedding_model=embedder.name,
        ))
    return len(pieces)


def reindex_profile(db: Session, profile_id: int) -> int:
    """Recalcule tous les vecteurs d'un profil (après un changement d'EMBEDDING_PROVIDER)."""
    embedder = get_embedder()
    docs = db.scalars(select(BrandDocument).where(BrandDocument.profile_id == profile_id)).all()
    return sum(index_document(db, d, embedder) for d in docs)


@dataclass
class Retrieved:
    text: str
    score: float
    document_id: int


def retrieve(db: Session, profile_id: int, query: str, k: int | None = None,
             min_score: float | None = None) -> list[Retrieved]:
    settings = get_settings()
    k = k or settings.rag_top_k
    min_score = settings.rag_min_score if min_score is None else min_score
    embedder = get_embedder()
    chunks = db.scalars(
        select(BrandChunk).where(BrandChunk.profile_id == profile_id,
                                 BrandChunk.embedding_model == embedder.name)
    ).all()
    if not chunks or not query.strip():
        return []
    matrix = np.array([c.embedding for c in chunks], dtype=np.float32)
    q = embedder.embed([query])[0]
    scores = matrix @ q
    order = np.argsort(-scores)
    results: list[Retrieved] = []
    seen_docs: dict[int, int] = {}
    for idx in order:
        if len(results) >= k or scores[idx] < min_score:
            break
        chunk = chunks[idx]
        # Diversité : au plus 2 extraits par document
        if seen_docs.get(chunk.document_id, 0) >= 2:
            continue
        seen_docs[chunk.document_id] = seen_docs.get(chunk.document_id, 0) + 1
        results.append(Retrieved(chunk.text, round(float(scores[idx]), 3), chunk.document_id))
    return results
