"""Identité de marque : import de documents et recherche (RAG, IA-3)."""
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm import LLMError
from app.ai.rag import IngestError, index_document, reindex_profile, retrieve, text_from_pdf, text_from_url
from app.database import get_db
from app.deps import get_owned_profile
from app.models import BrandDocument, BusinessProfile
from app.schemas import BrandDocumentOut, BrandSearchIn, BrandTextIn, BrandUrlIn

router = APIRouter(prefix="/profiles/{profile_id}/brand", tags=["Identité de marque (RAG)"])
MAX_PDF_BYTES = 15 * 1024 * 1024


def _out(doc: BrandDocument) -> BrandDocumentOut:
    return BrandDocumentOut(
        id=doc.id, source_type=doc.source_type, title=doc.title, source_url=doc.source_url,
        created_at=doc.created_at, n_chunks=len(doc.chunks), preview=doc.raw_text[:220],
    )


def _save(db: Session, doc: BrandDocument) -> BrandDocumentOut:
    try:
        index_document(db, doc)
    except IngestError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _out(doc)


@router.get("", response_model=list[BrandDocumentOut])
def list_documents(profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    docs = db.scalars(select(BrandDocument).where(BrandDocument.profile_id == profile.id)
                      .order_by(BrandDocument.created_at.desc())).all()
    return [_out(d) for d in docs]


@router.post("/text", response_model=BrandDocumentOut, status_code=status.HTTP_201_CREATED)
def add_text(data: BrandTextIn, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    title = data.title or data.text.strip().split("\n")[0][:80]
    return _save(db, BrandDocument(profile_id=profile.id, source_type=data.source_type, title=title,
                                   raw_text=data.text))


@router.post("/url", response_model=BrandDocumentOut, status_code=status.HTTP_201_CREATED)
def add_url(data: BrandUrlIn, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    try:
        title, text = text_from_url(data.url.strip())
    except IngestError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _save(db, BrandDocument(profile_id=profile.id, source_type="url", title=title,
                                   source_url=data.url.strip(), raw_text=text))


@router.post("/pdf", response_model=BrandDocumentOut, status_code=status.HTTP_201_CREATED)
async def add_pdf(file: UploadFile = File(...), profile: BusinessProfile = Depends(get_owned_profile),
                  db: Session = Depends(get_db)):
    data = await file.read()
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF trop volumineux (15 Mo maximum)")
    try:
        text = text_from_pdf(data)
    except IngestError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _save(db, BrandDocument(profile_id=profile.id, source_type="pdf",
                                   title=file.filename or "Document PDF", raw_text=text))


@router.post("/search")
def search(data: BrandSearchIn, profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    """Teste la recherche : quels extraits seraient injectés pour cette requête ?"""
    return [{"score": r.score, "document_id": r.document_id, "text": r.text}
            for r in retrieve(db, profile.id, data.query, k=5, min_score=0)]


@router.post("/reindex")
def reindex(profile: BusinessProfile = Depends(get_owned_profile), db: Session = Depends(get_db)):
    """À lancer après un changement d'EMBEDDING_PROVIDER."""
    try:
        n = reindex_profile(db, profile.id)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    db.commit()
    return {"chunks": n}


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, profile: BusinessProfile = Depends(get_owned_profile),
                    db: Session = Depends(get_db)):
    doc = db.get(BrandDocument, document_id)
    if doc is None or doc.profile_id != profile.id:
        raise HTTPException(status_code=404, detail="Document introuvable")
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
