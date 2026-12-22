"""One chat turn: plan queries → multi-query hybrid search → rerank → answer (JSON) → verify → stream.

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
from app.llm.base import ChatMessage, LLMError, LLMUnavailable
from app.llm.router import LLMRouter, get_planner_llm
from app.models import ChatSession, Chunk, DocStatus, Document, Message
from app.rag import citations
from app.rag.memory import load_history, maybe_summarize
from app.rag.prompts import (
    ANSWER_SYSTEM,
    NOT_FOUND,
    PLAN_SYSTEM,
    REPAIR_PROMPT,
    answer_user_prompt,
)
from app.rag.reranker import Reranker
from app.rag.vector_repo import VectorRepository

log = logging.getLogger("app.rag.chat")


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        return json.loads(m.group(0) if m else text)
    except (json.JSONDecodeError, AttributeError):
        return {"found": bool(text), "answer": text, "evidence": []}


async def plan_search(
    llm: LLMRouter,
    summary: str,
    history: list[ChatMessage],
    question: str,
    titles: list[str] | None = None,
) -> tuple[str, list[str]]:
    """One LLM call that (a) turns a follow-up into a standalone question and
    (b) writes extra search queries phrased the way the *document* would say the
    answer ("I'm a forensic psychotherapist" for "what is the narrator's job?").
    Falls back to the raw question if no provider is available."""
    convo = ""
    if history:
        convo = (f"Earlier summary: {summary}\n" if summary else "") + "\n".join(
            f"{m.role}: {m.content[:600]}" for m in history[-6:]
        )
    docs = ("Documents: " + "; ".join(titles) + "\n\n") if titles else ""
    prompt = (
        docs
        + (f"Conversation so far:\n{convo}\n\n" if convo else "")
        + f"Latest message: {question}"
    )
    try:
        res = await llm.complete(PLAN_SYSTEM, [ChatMessage("user", prompt)], json_mode=True)
        data = _parse_json(res.text)
    except (LLMUnavailable, LLMError):
        return question, [question]
    standalone = str(data.get("question") or "").strip() or question
    if len(standalone) > 1000:
        standalone = question
    extra = [str(q).strip() for q in (data.get("queries") or []) if str(q).strip()][:3]
    queries = [standalone] + [q for q in extra if q.lower() != standalone.lower()]
    return standalone, queries


_REF_LINE = re.compile(r"(\d+\s*$)|(\d+\s*[,–-]\s*\d+)")


def looks_like_reference_list(text: str) -> bool:
    """Index / contents pages: most lines end in page numbers or list number ranges."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 6:
        return False
    hits = sum(1 for ln in lines if _REF_LINE.search(ln) and len(ln) < 80)
    return hits / len(lines) >= 0.4


def _rrf(lists: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for lst in lists:
        for rank, cid in enumerate(lst):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores, key=lambda c: -scores[c])


def retrieve(
    db: Session,
    repo: VectorRepository,
    reranker: Reranker,
    sess: ChatSession,
    query: str,
    doc_ids: list[str] | None,
    extra_queries: list[str] | None = None,
) -> list[Chunk]:
    """Hybrid search for the question and each planned query, fuse the result lists
    (RRF), then rerank the union against the question itself."""
    s = get_settings()
    lists = []
    for q in [query] + [x for x in (extra_queries or []) if x != query]:
        hits = repo.search(
            user_id=sess.user_id,
            session_id=sess.id,
            query=q,
            limit=s.prefetch_k,
            prefetch=s.prefetch_k,
            doc_ids=doc_ids,
        )
        lists.append([h.chunk_id for h in hits])
    ids = _rrf(lists)[: s.rerank_candidates]
    if not ids:
        return []
    rows = db.exec(
        select(Chunk).where(
            Chunk.id.in_(ids), Chunk.session_id == sess.id, Chunk.user_id == sess.user_id
        )
    ).all()
    by_id = {c.id: c for c in rows}
    cands = [by_id[i] for i in ids if i in by_id]
    scores = reranker.scores(query, [c.text for c in cands])
    # back-of-book index / table-of-contents chunks match every keyword but never
    # answer anything: push them down
    scores = [
        sc - 3.0 if looks_like_reference_list(c.text) else sc
        for sc, c in zip(scores, cands, strict=True)
    ]
    # Fuse the retrieval order with the cross-encoder order instead of trusting the
    # reranker alone: on the real-book benchmark the (English-only) reranker alone
    # dropped a correct passage that hybrid retrieval had at rank 1; fusion kept 28/28.
    by_rerank = [c.id for _, c in sorted(zip(scores, cands, strict=True), key=lambda t: -t[0])]
    by_id = {c.id: c for c in cands}
    ranked = [by_id[cid] for cid in _rrf([[c.id for c in cands], by_rerank])][: s.top_k]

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


def _verify_all(data: dict, excerpts: list[dict], labels: dict) -> list[citations.Evidence]:
    """Verify every quote the model gave. Each quote is tried against the excerpt it
    named first, then every other excerpt it saw (models often mislabel which excerpt
    a genuine quote came from). Locations always come from where the quote is found."""
    by_n = {e["n"]: e for e in excerpts}
    seen, evidence = set(), []
    for ev in data.get("evidence") or []:
        if not isinstance(ev, dict):
            continue
        quote = str(ev.get("quote") or "")
        try:
            n = int(ev.get("n"))
        except (TypeError, ValueError):
            n = None
        if (n, quote) in seen:
            continue
        seen.add((n, quote))
        order = ([by_n[n]] if n in by_n else []) + [e for e in excerpts if e["n"] != n]
        v = None
        for ex in order:
            c, d = ex["chunk"], ex["doc"]
            v = citations.verify(
                n if n is not None else ex["n"],
                quote,
                c.text,
                c.line_map_json,
                document_id=d.id,
                filename=d.filename,
                chunk_id=c.id,
                layout=d.layout,
                page_labels=labels[d.id],
            )
            if v:
                break
        if v:
            evidence.append(v)
        else:
            log.warning("dropped unverifiable quote for [%s]: %r", n, quote[:200])
    return evidence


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
    titles = [d.filename for d in ready]
    query, queries = await plan_search(get_planner_llm(), summary, history, question, titles)

    yield {"type": "status", "stage": "searching", "query": query}
    chunks = retrieve(db, repo, reranker, sess, query, doc_ids or None, queries[1:])

    labels = {d.id: json.loads(d.page_labels_json or "{}") for d in docs.values()}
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
                    d.layout, c.page_start, c.line_start, c.page_end, c.line_end, labels[d.id]
                ),
            }
        )

    provider = None
    evidence: list[citations.Evidence] = []
    if not excerpts:
        answer = NOT_FOUND
    else:
        yield {"type": "status", "stage": "answering"}
        # earlier turns only need their gist; keeps prompts small for free-tier limits
        short_history = [ChatMessage(m.role, m.content[:700]) for m in history]
        msgs = short_history + [
            ChatMessage(
                "user", answer_user_prompt(question, excerpts, [d.summary or "" for d in ready])
            )
        ]
        try:
            res = await llm.complete(ANSWER_SYSTEM, msgs, json_mode=True)
        except (LLMUnavailable, LLMError) as exc:
            log.warning("all providers down: %s", exc)
            yield {
                "type": "error",
                "message": "All free AI quotas are in use right now (rate limit). Wait about a minute, then press Retry.",
            }
            return
        provider = res.provider
        data = _parse_json(res.text)

        yield {"type": "status", "stage": "verifying"}
        evidence = _verify_all(data, excerpts, labels)
        if data.get("found", True) and data.get("answer") and not evidence:
            # The model claims an answer but no quote checks out (empty / paraphrased
            # quotes happen on small free models). Ask once for exact sentences; the
            # retry goes through the same strict verification.
            try:
                res2 = await llm.complete(
                    ANSWER_SYSTEM,
                    msgs + [ChatMessage("assistant", res.text), ChatMessage("user", REPAIR_PROMPT)],
                    json_mode=True,
                )
                data2 = _parse_json(res2.text)
                evidence2 = _verify_all(data2, excerpts, labels)
                if evidence2:
                    data, evidence, provider = data2, evidence2, res2.provider
            except (LLMUnavailable, LLMError):
                pass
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
