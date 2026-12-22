import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    id: str = Field(default_factory=_uuid, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    created_at: datetime = Field(default_factory=_now)


class ChatSession(SQLModel, table=True):
    __tablename__ = "sessions"
    id: str = Field(default_factory=_uuid, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    title: str = "New session"
    created_at: datetime = Field(default_factory=_now)


class DocStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class Document(SQLModel, table=True):
    id: str = Field(default_factory=_uuid, primary_key=True)
    session_id: str = Field(foreign_key="sessions.id", index=True, ondelete="CASCADE")
    user_id: str = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    filename: str
    mime: str
    layout: str = "page_line"  # see app.ingestion.types.Layout
    status: DocStatus = DocStatus.pending
    error: str | None = None
    page_count: int = 0
    ocr_pages: int = 0
    page_labels_json: str = "{}"
    progress: int = 0  # 0-100 while processing
    progress_note: str = ""  # e.g. "Reading scanned pages (OCR) 120/335"  # PDF page -> printed page number, when the book has them
    summary: str | None = None
    created_at: datetime = Field(default_factory=_now)


class Chunk(SQLModel, table=True):
    id: str = Field(default_factory=_uuid, primary_key=True)
    document_id: str = Field(foreign_key="document.id", index=True, ondelete="CASCADE")
    session_id: str = Field(index=True)
    user_id: str = Field(index=True)
    ord: int
    section: str = ""
    page_start: int
    line_start: int
    page_end: int
    line_end: int
    line_map_json: str  # [[char_offset, page, line, x0, y0, x1, y1], ...]
    text: str


class Message(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(foreign_key="sessions.id", index=True, ondelete="CASCADE")
    role: str  # user | assistant
    content: str
    citations_json: str = "[]"
    created_at: datetime = Field(default_factory=_now)


class SessionSummary(SQLModel, table=True):
    session_id: str = Field(foreign_key="sessions.id", primary_key=True, ondelete="CASCADE")
    summary: str = ""
    upto_message_id: int = 0
