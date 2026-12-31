# Docs with proof: RAG over any document, with verifiable citations

Upload a book, an article or a report (**PDF, scanned PDF, DOCX, EPUB, TXT, MD**) and ask questions about it. Every answer cites its source: **document, page, line range and the exact quote**, and clicking a citation highlights those lines in the PDF.

![Clicking a citation highlights the exact lines in the 1859 edition of On the Origin of Species](demo/docs-with-proof/proof.gif)

**[Watch the 76-second demo](demo/docs-with-proof/docs-with-proof.mp4)**: real app, real answers, waiting time shortened and labeled. [How it was made](demo/README.md).

> **Q:** Who saved the fleet during the storm?
> **A:** The harbor master, Elena Ruiz, saved most of the fleet by ordering every vessel to leave the bay [1].
> **[1] velmora.pdf, page 2, lines 2–4:** “The harbor master, Elena Ruiz, ordered every vessel to leave the bay and ride out the storm in open water, a decision that saved most of the fleet.”

## Highlights

- **Proof that can't be hallucinated.** The LLM only names the excerpt and a quote. The server finds the quote in the stored source text (exact match, then fuzzy match ≥ 90) and computes page, line numbers and bounding boxes from a per-chunk line map. Invented quotes are dropped, and an answer without verified evidence becomes "not found".
- **Strict isolation** between users, sessions and documents, enforced at six independent layers. The isolation test suite was mutation-tested: it fails when the tenant filter is removed.
- **Query planning**: the LLM rewrites each question into 2–3 searches phrased the way the book would word the answer; results are fused with RRF.
- **Hybrid retrieval** in **Qdrant**: multilingual dense vectors (`intfloat/multilingual-e5-small`, int8 ONNX) plus sparse BM25, fused with RRF, then a local cross-encoder reranker whose ranking is fused with the retrieval ranking. Qdrant uses payload-based multi-tenancy (`user_id`/`session_id` tenant indexes).
- **Conversation memory per session**: follow-ups are rewritten into standalone queries, and older turns are folded into a rolling summary.
- **Free to run**: local CPU embeddings, and free-tier LLMs with automatic fallback across five quota pools, with a circuit breaker and a retry round.
- **Printed page numbers**: "page 229 (printed p. 205)", taken from PDF page labels or from the book's own footer numbers.
- **OCR** for scanned pages with Tesseract (eng/fra/ara), keeping line positions.
- **Multilingual**: ask in French about an English document and get a French answer citing the English source.

## How it works

The full diagrams are in **[docs/architecture.md](docs/architecture.md)**: architecture, ingestion flow, document lifecycle, the chat sequence, how proof is built, the isolation layers, the data model and LLM fallback.

```mermaid
flowchart LR
    U([Browser]) --> FE[Next.js] -->|/api proxy| BE[FastAPI]
    BE --> ING["Ingestion<br/>parse · OCR · clean · chunk"]
    ING --> EMB["Local embeddings<br/>e5-small + BM25"] --> Q[(Qdrant)]
    ING --> DB[(SQLite<br/>chunks + line maps)]
    BE --> RAG["Chat<br/>plan queries → multi-query hybrid search<br/>→ rank fusion → answer → verify quotes"]
    RAG --> Q & DB
    RAG --> LLM{{Gemini → Groq}}
```

## Tested on real books

Five real books (673-page technical, fully scanned 337-page psychology, fiction, science, self-help), 34 reader-style questions, run repeatedly:

- **98.3%** of answered questions correct with a verified page and line proof (116/118); every out-of-scope trap refused
- Retrieval recall@8 **28/28** (no LLM involved)
- A 337-page scanned book OCR'd and indexed in ~6.5 min on a 4-core laptop

The 16 problems found on the way and how each was fixed: **[docs/evaluation.md](docs/evaluation.md)**. Rerun with `backend/eval/`.

## Stack

| Layer | Choice |
|---|---|
| Backend | FastAPI, SQLModel/SQLite, SSE streaming, JWT httpOnly cookie |
| Parsing | PyMuPDF (line-level bboxes), python-docx, ebooklib, Tesseract OCR |
| Retrieval | Qdrant (dense + sparse, RRF), fastembed (e5-small int8, BM25, MiniLM reranker) |
| Proof | rapidfuzz quote alignment → char-offset line map → page/line/bbox |
| LLM | 5 free quota pools: Gemini 3.5 Flash / Flash-Lite, Groq gpt-oss-120b / qwen3.8-27b / gpt-oss-20b (REST, JSON mode); light planner chain |
| Frontend | Next.js 15, React 19, Tailwind 4, react-pdf |
| Ops | Docker Compose, uv, GitHub PR workflow |

## Run it

Requirements: Docker, plus [uv](https://docs.astral.sh/uv/), Node 22 and `tesseract-ocr` for local development. You also need free API keys from [Google AI Studio](https://aistudio.google.com) and/or [Groq](https://console.groq.com).

```bash
cp backend/.env.example backend/.env      # add GEMINI_API_KEY and GROQ_API_KEY

# everything in Docker
docker compose up --build                  # http://localhost:3000

# or local dev
docker compose up -d qdrant
cd backend && uv sync && uv run uvicorn app.main:app --reload     # :8000
cd frontend && npm install && npm run dev                         # :3000
```

The first ingestion downloads the local models (~220 MB) into `data/models`.

## Tests

```bash
cd backend && uv run pytest
```

There are 61 tests (one is skipped when Tesseract is installed). They run without Docker or API keys (they use in-memory Qdrant, a deterministic embedder and a fake LLM that records prompts). They cover:

- **Isolation**: cross-user 404s on every route; exact-match queries never return another session's chunks; history never leaks between sessions; the document filter can't reach other sessions; deletes purge vectors, rows and files.
- **Citations**: exact page/line for single- and multi-line quotes; fuzzy quotes resolve to the source text; fabricated quotes are rejected; real line numbers for TXT.
- **Parsing**: PDF/DOCX/EPUB/TXT locations, header/footer removal, real OCR of a scanned page.
- Chunk offsets, LLM fallback and circuit breaker, uploads and auth.

## Project layout

```
backend/app/
  auth/        JWT + ownership guards (get_owned_session → 404)
  api/         auth, sessions, documents, chat (SSE)
  ingestion/   parsers, ocr, cleaner, chunker (line maps), pipeline
  rag/         embeddings, vector_repo (only Qdrant client), reranker,
               prompts, memory, citations (proof), chat_service
  llm/         gemini, groq, router (fallback + circuit breaker), fake
frontend/      Next.js app: sessions, uploads, chat, proof cards, PDF viewer
docs/          architecture diagrams (Mermaid)
demo/          demo video, its recording playbooks and the compositor
```

## License

[MIT](LICENSE). PyMuPDF, used to read PDFs, has its own license (AGPL or commercial).
