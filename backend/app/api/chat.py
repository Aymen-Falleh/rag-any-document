import json
from datetime import datetime

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import select

from app.auth.deps import DB, OwnedSession
from app.llm.router import get_llm
from app.models import Message
from app.rag.chat_service import answer_turn
from app.services.container import get_reranker, get_vector_repo

router = APIRouter(prefix="/sessions/{session_id}", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    document_ids: list[str] | None = None


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    citations: list
    created_at: datetime


@router.get("/messages", response_model=list[MessageOut])
def list_messages(sess: OwnedSession, db: DB):
    rows = db.exec(select(Message).where(Message.session_id == sess.id).order_by(Message.id)).all()
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            citations=json.loads(m.citations_json),
            created_at=m.created_at,
        )
        for m in rows
    ]


@router.post("/chat")
async def chat(body: ChatIn, sess: OwnedSession, db: DB):
    async def stream():
        async for event in answer_turn(
            db, get_llm(), get_vector_repo(), get_reranker(), sess, body.message, body.document_ids
        ):
            yield f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
