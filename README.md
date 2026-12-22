# RAG for any document

Upload any document (PDF, scanned PDF, DOCX, EPUB, TXT/MD) and chat with it. Every answer comes with **proof**: document, page, line range and a verbatim quote, verified server-side.

- Multi-user, multi-session; each session has its own documents and memory. Strict isolation between users, sessions and documents.
- Hybrid retrieval (dense `multilingual-e5-small` + sparse BM25) in **Qdrant** with payload-based multi-tenancy, local cross-encoder reranking.
- Free LLMs: **Gemini 2.5 Flash** with automatic **Groq** fallback.
- FastAPI backend, Next.js frontend, Docker Compose.

> Diagrams of the full pipeline are added in `docs/` once the system is tested.

## Quick start (dev)

```bash
docker compose up -d qdrant
cd backend && cp .env.example .env   # fill in GEMINI_API_KEY / GROQ_API_KEY
uv run uvicorn app.main:app --reload
```
