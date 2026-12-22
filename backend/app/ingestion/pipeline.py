"""Background ingestion: parse → clean → chunk → store rows → embed + index → summary."""

import asyncio
import json
import logging
import time
from pathlib import Path

from sqlmodel import Session

from app.config import get_settings
from app.db import get_engine
from app.ingestion.chunker import chunk
from app.ingestion.cleaner import clean
from app.ingestion.parsers import UnsupportedDocument, parse
from app.llm.base import ChatMessage, LLMUnavailable
from app.llm.router import get_llm
from app.models import Chunk, DocStatus, Document
from app.rag.prompts import DOC_SUMMARY_SYSTEM
from app.rag.vector_repo import ChunkPoint
from app.services.container import get_vector_repo

log = logging.getLogger(__name__)


def stored_path(doc: Document) -> Path:
    ext = Path(doc.filename).suffix.lower()
    return get_settings().uploads_dir / doc.user_id / doc.session_id / f"{doc.id}{ext}"


def process_document(document_id: str) -> None:
    s = get_settings()
    with Session(get_engine()) as db:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        doc.status = DocStatus.processing
        db.add(doc)
        db.commit()
        last = {"t": 0.0}

        def progress(pct: int, note: str, force: bool = False) -> None:
            # big books report hundreds of steps; write at most ~2x per second
            now = time.monotonic()
            if force or now - last["t"] > 0.5:
                last["t"] = now
                doc.progress, doc.progress_note = max(0, min(99, pct)), note
                db.add(doc)
                db.commit()

        try:
            path = stored_path(doc)
            progress(2, "Reading the document", force=True)
            parsed = clean(
                parse(
                    path,
                    s.ocr_languages,
                    on_progress=lambda d, t: progress(
                        2 + int(38 * d / max(t, 1)), f"Reading scanned pages (OCR) {d}/{t}"
                    ),
                )
            )
            progress(40, "Splitting into passages", force=True)
            pieces = chunk(parsed, s.chunk_tokens, s.chunk_overlap)
            if not pieces:
                raise UnsupportedDocument("No readable text in document")
            # parsers fall back to the file stem, which is our internal id: use the upload name
            title = (
                parsed.title
                if parsed.title and parsed.title != path.stem
                else Path(doc.filename).stem
            )
            rows = [
                Chunk(
                    document_id=doc.id,
                    session_id=doc.session_id,
                    user_id=doc.user_id,
                    ord=c.ord,
                    section=c.section,
                    page_start=c.page_start,
                    line_start=c.line_start,
                    page_end=c.page_end,
                    line_end=c.line_end,
                    line_map_json=json.dumps(c.line_map_rows()),
                    text=c.text,
                )
                for c in pieces
            ]
            db.add_all(rows)
            doc.layout = parsed.layout
            doc.page_count = parsed.page_count
            doc.ocr_pages = len(parsed.ocr_pages)
            doc.page_labels_json = json.dumps(parsed.page_labels)
            db.commit()

            get_vector_repo().upsert(
                [
                    ChunkPoint(
                        chunk_id=r.id,
                        document_id=doc.id,
                        session_id=doc.session_id,
                        user_id=doc.user_id,
                        ord=r.ord,
                        text=f"{title} › {r.section}\n{r.text}"
                        if r.section
                        else f"{title}\n{r.text}",
                    )
                    for r in rows
                ],
                on_batch=lambda d, t: progress(
                    45 + int(54 * d / max(t, 1)), f"Indexing passages {d}/{t}"
                ),
            )
            doc.progress, doc.progress_note = 100, ""
            # searchable now: don't make the user wait on the (optional) LLM summary
            doc.status = DocStatus.ready
            db.add(doc)
            db.commit()
            doc.summary = _summarize(title, rows)
        except UnsupportedDocument as exc:
            doc.status, doc.error = DocStatus.failed, str(exc)
        except Exception as exc:  # keep the worker alive, surface the error to the UI
            log.exception("ingestion failed for %s", document_id)
            doc.status, doc.error = DocStatus.failed, f"Processing error: {exc}"[:500]
        db.add(doc)
        db.commit()


def _summarize(title: str, rows: list[Chunk]) -> str | None:
    opening = "\n".join(r.text for r in rows[:4])[:6000]
    try:
        res = asyncio.run(
            get_llm().complete(
                DOC_SUMMARY_SYSTEM, [ChatMessage("user", f"Title: {title}\n\n{opening}")]
            )
        )
        return f"{title}: {res.text.strip()}"[:1200]
    except (LLMUnavailable, RuntimeError) as exc:
        log.warning("summary skipped: %s", exc)
        return title
