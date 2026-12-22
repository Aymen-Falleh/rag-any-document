"""Retrieval benchmark (no LLM calls): recall@k of the ground-truth passage for
reranker-only, retrieval-only, and fused rankings.

    uv run python -m eval.bench_retrieval
"""

import re

from sqlmodel import Session, select

from app.db import get_engine
from app.models import ChatSession, Chunk
from app.rag.chat_service import looks_like_reference_list
from app.services.container import get_reranker, get_vector_repo
from eval import questions as ev
from eval.common import load_state

state = load_state()
K = 8


def rrf(lists, k=60):
    sc = {}
    for l in lists:
        for r, c in enumerate(l):
            sc[c] = sc.get(c, 0) + 1 / (k + r + 1)
    return sorted(sc, key=lambda c: -sc[c])


def main():
    repo, rr = get_vector_repo(), get_reranker()
    tot = {"rerank": 0, "retrieval": 0, "fused": 0, "in_candidates": 0}
    n = 0
    with Session(get_engine()) as db:
        for book, items in ev.Q.items():
            sess = db.get(ChatSession, state["books"][book]["sid"])
            for it in items:
                q, gt = it[0], it[2]
                if gt is None or (len(it) > 3):
                    continue
                n += 1
                hits = repo.search(
                    user_id=sess.user_id, session_id=sess.id, query=q, limit=40, prefetch=40
                )
                ids = [h.chunk_id for h in hits]
                rows = {c.id: c for c in db.exec(select(Chunk).where(Chunk.id.in_(ids))).all()}
                cands = [rows[i] for i in ids]
                rx = re.compile(gt, re.IGNORECASE)
                good = {c.id for c in cands if rx.search(c.text.replace("\n", " "))}
                s = rr.scores(q, [c.text for c in cands])
                s = [x - 3 if looks_like_reference_list(c.text) else x for x, c in zip(s, cands)]
                by_rerank = [c.id for _, c in sorted(zip(s, cands), key=lambda t: -t[0])]
                fused = rrf([ids, by_rerank])
                res = {"rerank": by_rerank[:K], "retrieval": ids[:K], "fused": fused[:K]}
                tot["in_candidates"] += bool(good)
                line = []
                for name, top in res.items():
                    ok = bool(good & set(top))
                    tot[name] += ok
                    line.append(f"{name}={'Y' if ok else '-'}")
                print(f"{book:6} {' '.join(line)} cand={'Y' if good else '-'}  {q[:60]}")
    print(f"\nrecall@{K} over {n} questions: " + "  ".join(f"{k}={v}/{n}" for k, v in tot.items()))


if __name__ == "__main__":
    main()
