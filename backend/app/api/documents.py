from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import select

from app.auth.deps import DB, OwnedDocument, OwnedSession
from app.config import get_settings
from app.ingestion.parsers import SUPPORTED
from app.ingestion.pipeline import process_document, stored_path
from app.models import Document
from app.services.container import get_vector_repo

router = APIRouter(prefix="/sessions/{session_id}/documents", tags=["documents"])


class DocumentOut(BaseModel):
    id: str
    filename: str
    mime: str
    layout: str
    status: str
    error: str | None
    page_count: int
    ocr_pages: int
    progress: int
    progress_note: str
    summary: str | None
    created_at: datetime


@router.post("", response_model=DocumentOut, status_code=201)
async def upload(file: UploadFile, sess: OwnedSession, db: DB, tasks: BackgroundTasks):
    name = Path(file.filename or "document").name
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Unsupported type {ext or '(none)'}. Allowed: {', '.join(SUPPORTED)}",
        )
    doc = Document(session_id=sess.id, user_id=sess.user_id, filename=name, mime=SUPPORTED[ext])
    dest = stored_path(doc)
    dest.parent.mkdir(parents=True, exist_ok=True)
    limit = get_settings().max_upload_mb * 1024 * 1024
    size = 0
    with dest.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "File too large")
            out.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty file")
    db.add(doc)
    if sess.title == "New session":  # name the session after its first document
        sess.title = Path(name).stem[:120]
        db.add(sess)
    db.commit()
    db.refresh(doc)
    tasks.add_task(process_document, doc.id)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(sess: OwnedSession, db: DB):
    return db.exec(
        select(Document).where(Document.session_id == sess.id).order_by(Document.created_at)
    ).all()


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc: OwnedDocument):
    return doc


@router.get("/{doc_id}/file")
def download(doc: OwnedDocument):
    path = stored_path(doc)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File missing")
    return FileResponse(
        path, media_type=doc.mime, filename=doc.filename, content_disposition_type="inline"
    )


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc: OwnedDocument, db: DB):
    get_vector_repo().delete_document(
        user_id=doc.user_id, session_id=doc.session_id, document_id=doc.id
    )
    stored_path(doc).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
