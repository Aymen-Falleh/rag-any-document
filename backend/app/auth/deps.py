"""Auth and ownership dependencies.

Isolation rule #1: the user identity comes ONLY from the signed token, never from
request bodies or query params. Rule #2: every session-scoped route resolves the
session through `get_owned_session`, which returns 404 for sessions the caller
does not own (so session IDs cannot be probed).
"""

from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlmodel import Session, select

from app.auth.security import decode_token
from app.db import get_db
from app.models import ChatSession, Document, User

COOKIE_NAME = "access_token"

DB = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DB,
    access_token: Annotated[str | None, Cookie()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    token = access_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    user_id = decode_token(token) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_owned_session(session_id: str, user: CurrentUser, db: DB) -> ChatSession:
    sess = db.exec(
        select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id)
    ).first()
    if sess is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    return sess


OwnedSession = Annotated[ChatSession, Depends(get_owned_session)]


def get_owned_document(doc_id: str, sess: OwnedSession, db: DB) -> Document:
    doc = db.exec(
        select(Document).where(Document.id == doc_id, Document.session_id == sess.id)
    ).first()
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


OwnedDocument = Annotated[Document, Depends(get_owned_document)]
