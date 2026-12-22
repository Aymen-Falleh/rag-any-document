# Real-book evaluation

Questions in `questions.py`; results and write-up in [`docs/evaluation.md`](../../docs/evaluation.md).

1. Put the books listed in `questions.py` (`BOOKS`) in `test_documents/` at the repo root (gitignored).
2. Start Qdrant and the backend (`docker compose up -d qdrant`, `uv run uvicorn app.main:app`).
3. From `backend/`:

```bash
uv run python -m eval.ingest_books           # upload + time ingestion (writes eval/.state.json)
uv run python -m eval.run_eval               # ask all questions, score facts/proof/latency
uv run python -m eval.bench_retrieval        # retrieval-only recall@8, no LLM calls
```

`run_eval` makes ~3 LLM calls per question; two full runs in a row can exhaust free-tier quotas.
