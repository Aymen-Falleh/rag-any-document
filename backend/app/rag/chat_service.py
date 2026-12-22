"""One chat turn: condense → hybrid search → rerank → answer (JSON) → verify proof → stream.

Yields events (dicts) consumed by the SSE endpoint:
  {"type": "status", "stage": "..."}
  {"type": "token", "text": "..."}
  {"type": "evidence", "items": [Evidence...]}
  {"type": "done", "message_id": int, "provider": "..."}
  {"type": "error", "message": "..."}
"""

import json
import logging
import re
from collections.abc import AsyncIterator

from sqlmodel import Session, select

from app.config import get_settings
from app.ingestion.chunker import est_tokens
from app.llm.base import ChatMessage, LLMUnavailable
from app.llm.router import LLMRouter
from app.models import ChatSession, Chunk, DocStatus, Document, Message
from app.rag import citations
from app.rag.memory import load_history, maybe_summarize
from app.rag.prompts import ANSWER_SYSTEM, CONDENSE_SYSTEM, NOT_FOUND, answer_user_prompt
from app.rag.reranker import Reranker
from app.rag.vector_repo import VectorRepository

log = logging.getLogger(__name__)


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        return json.loads(m.group(0) if m else text)
    except (json.JSONDecodeError, AttributeError):
        return {"found": bool(text), "answer": text, "evidence": []}


async def condense(llm: LLMRouter, summary: str, history: list[ChatMessage], question: str) -> str:
    if not history:
        return question
    convo = (f"Earlier summary: {summary}\n" if summary else "") + "\n".join(
        f"{m.role}: {m.content[:600]}" for m in history[-6:]
    )
    try:
        res = await llm.complete(
            CONDENSE_SYSTEM, [ChatMessage("user", f"{convo}\n\nLatest message: {question}")]
        )
        q = res.text.strip().strip('"')
        return q if 0 < len(q) < 1000 else question
    except LLMUnavailable:
        return question


def retrieve(
    db: Session,
    repo: VectorRepository,
    reranker: Reranker,
    sess: ChatSession,
    query: str,
    doc_ids: list[str] | None,
) -> list[Chunk]:
    s = get_settings()
    hits = repo.search(
        user_id=sess.user_id,
        session_id=sess.id,
        query=query,
        limit=s.prefetch_k,
        prefetch=s.prefetch_k,
        doc_ids=doc_ids,
    )
    if not hits:
        return []
    ids = [h.chunk_id for h in hits]
    rows = db.exec(
        select(Chunk).where(
            Chunk.id.in_(ids), Chunk.session_id == sess.id, Chunk.user_id == sess.user_id
        )
    ).all()
    by_id = {c.id: c for c in rows}
    cands = [by_id[i] for i in ids if i in by_id]
    scores = reranker.scores(query, [c.text for c in cands])
    ranked = [c for _, c in sorted(zip(scores, cands, strict=True), key=lambda t: -t[0])][: s.top_k]

    # neighbour expansion within budget (same document, same session), kept next to the anchor
    budget = s.max_context_tokens - sum(est_tokens(c.text) for c in ranked)
    out: list[Chunk] = []
    seen: set[str] = {c.id for c in ranked}
    for c in ranked:
        nbs = {
            nb.ord: nb
            for nb in db.exec(
                select(Chunk).where(
                    Chunk.document_id == c.document_id,
                    Chunk.session_id == sess.id,
                    Chunk.user_id == sess.user_id,
                    Chunk.ord.in_([c.ord - 1, c.ord + 1]),
                )
            ).all()
        }
        group = []
        for o in (c.ord - 1, c.ord, c.ord + 1):
            nb = c if o == c.ord else nbs.get(o)
            if nb is None:
                continue
            if nb is not c:
                if nb.id in seen or est_tokens(nb.text) > budget:
                    continue
                budget -= est_tokens(nb.text)
                seen.add(nb.id)
            group.append(nb)
        out.extend(group)
    return out


async def answer_turn(
    db: Session,
    llm: LLMRouter,
    repo: VectorRepository,
    reranker: Reranker,
    sess: ChatSession,
    question: str,
    doc_ids: list[str] | None = None,
) -> AsyncIterator[dict]:
    docs = {d.id: d for d in db.exec(select(Document).where(Document.session_id == sess.id)).all()}
    if doc_ids:
        doc_ids = [d for d in doc_ids if d in docs]  # only this session's documents
    ready = [d for d in docs.values() if d.status == DocStatus.ready]
    if not ready:
        yield {"type": "error", "message": "No processed document in this session yet."}
        return

    summary, history = load_history(db, sess.id)
    yield {"type": "status", "stage": "understanding"}
    query = await condense(llm, summary, history, question)

    yield {"type": "status", "stage": "searching", "query": query}
    chunks = retrieve(db, repo, reranker, sess, query, doc_ids or None)

    excerpts = []
    for i, c in enumerate(chunks, start=1):
        d = docs[c.document_id]
        excerpts.append(
            {
                "n": i,
                "chunk": c,
                "doc": d,
                "filename": d.filename,
                "text": c.text,
                "location": citations.location_label(
                    d.layout, c.page_start, c.line_start, c.page_end, c.line_end
                ),
            }
        )

    provider = None
    evidence: list[citations.Evidence] = []
    if not excerpts:
        answer = NOT_FOUND
    else:
        yield {"type": "status", "stage": "answering"}
        msgs = history + [
            ChatMessage(
                "user", answer_user_prompt(question, excerpts, [d.summary or "" for d in ready])
            )
        ]
        try:
            res = await llm.complete(ANSWER_SYSTEM, msgs, json_mode=True)
        except LLMUnavailable as exc:
            log.warning("all providers down: %s", exc)
            yield {
                "type": "error",
                "message": "The AI providers are busy (free tier limit). Try again in a minute.",
            }
            return
        provider = res.provider
        data = _parse_json(res.text)

        yield {"type": "status", "stage": "verifying"}
        by_n = {e["n"]: e for e in excerpts}
        seen = set()
        for ev in data.get("evidence") or []:
            try:
                n = int(ev.get("n"))
            except (TypeError, ValueError):
                continue
            ex = by_n.get(n)
            if ex is None or (n, ev.get("quote")) in seen:
                continue
            seen.add((n, ev.get("quote")))
            c, d = ex["chunk"], ex["doc"]
            v = citations.verify(
                n,
                str(ev.get("quote") or ""),
                c.text,
                c.line_map_json,
                document_id=d.id,
                filename=d.filename,
                chunk_id=c.id,
                layout=d.layout,
            )
            if v:
                evidence.append(v)
            else:
                log.info("dropped unverifiable quote for [%s]", n)
        answer = str(data.get("answer") or "").strip()
        if not data.get("found", True) or not evidence or not answer:
            answer, evidence = NOT_FOUND, []
        else:
            answer = citations.strip_unverified_markers(answer, {e.n for e in evidence})

    # stream answer text in small pieces (answer is produced as one JSON object)
    for piece in re.findall(r"\S+\s*", answer):
        yield {"type": "token", "text": piece}
    ev_dicts = [e.to_dict() for e in evidence]
    yield {"type": "evidence", "items": ev_dicts}

    db.add(Message(session_id=sess.id, role="user", content=question))
    msg = Message(
        session_id=sess.id, role="assistant", content=answer, citations_json=json.dumps(ev_dicts)
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    yield {"type": "done", "message_id": msg.id, "provider": provider}
    try:
        await maybe_summarize(db, sess.id, llm)
    except LLMUnavailable:
        pass
