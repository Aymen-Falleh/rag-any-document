"""Per-session conversation memory: recent turns + rolling summary of older ones.

Everything is loaded by session_id from the DB for each request; nothing is kept
in process memory, so sessions can never bleed into each other.
"""

from sqlmodel import Session, select

from app.config import get_settings
from app.llm.base import ChatMessage
from app.llm.router import LLMRouter
from app.models import Message, SessionSummary
from app.rag.prompts import SUMMARY_SYSTEM


def load_history(db: Session, session_id: str) -> tuple[str, list[ChatMessage]]:
    s = get_settings()
    summ = db.get(SessionSummary, session_id)
    after = summ.upto_message_id if summ else 0
    rows = db.exec(
        select(Message)
        .where(Message.session_id == session_id, Message.id > after)
        .order_by(Message.id.desc())
        .limit(s.history_turns * 2)
    ).all()
    msgs = [ChatMessage(m.role, m.content) for m in reversed(rows)]
    return (summ.summary if summ else ""), msgs


async def maybe_summarize(db: Session, session_id: str, llm: LLMRouter) -> None:
    """Fold old turns into the rolling summary once history grows past the limit."""
    s = get_settings()
    summ = db.get(SessionSummary, session_id) or SessionSummary(session_id=session_id)
    rows = db.exec(
        select(Message)
        .where(Message.session_id == session_id, Message.id > summ.upto_message_id)
        .order_by(Message.id)
    ).all()
    keep = s.history_turns * 2
    if len(rows) <= s.summarize_after_turns * 2:
        return
    old = rows[:-keep]
    transcript = "\n".join(f"{m.role}: {m.content[:1500]}" for m in old)
    prior = f"Previous summary:\n{summ.summary}\n\n" if summ.summary else ""
    res = await llm.complete(SUMMARY_SYSTEM, [ChatMessage("user", prior + transcript)])
    summ.summary = res.text.strip()
    summ.upto_message_id = old[-1].id
    db.add(summ)
    db.commit()
