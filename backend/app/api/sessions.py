from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlmodel import select

from app.auth.deps import DB, CurrentUser, OwnedSession
from app.models import ChatSession
from app.services.cleanup import purge_session

router = APIRouter(prefix="/sessions", tags=["sessions"])


class SessionIn(BaseModel):
    title: str = Field(default="New session", max_length=120)


class SessionOut(BaseModel):
    id: str
    title: str
    created_at: datetime


@router.get("", response_model=list[SessionOut])
def list_sessions(user: CurrentUser, db: DB):
    rows = db.exec(
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.created_at.desc())
    ).all()
    return rows


@router.post("", response_model=SessionOut, status_code=201)
def create_session(body: SessionIn, user: CurrentUser, db: DB):
    sess = ChatSession(user_id=user.id, title=body.title)
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


@router.get("/{session_id}", response_model=SessionOut)
def get_session(sess: OwnedSession):
    return sess


@router.patch("/{session_id}", response_model=SessionOut)
def rename_session(body: SessionIn, sess: OwnedSession, db: DB):
    sess.title = body.title
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


@router.delete("/{session_id}", status_code=204)
def delete_session(sess: OwnedSession, db: DB):
    purge_session(db, sess)
