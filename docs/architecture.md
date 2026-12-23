# How the system works

These diagrams describe the system as built and tested: 41 automated tests, an end-to-end run against real Gemini/Groq models and Qdrant, and a browser walkthrough.

1. [Architecture](#1-architecture)
2. [Ingestion: from upload to searchable chunks](#2-ingestion-from-upload-to-searchable-chunks)
3. [Document status lifecycle](#3-document-status-lifecycle)
4. [A chat turn, step by step](#4-a-chat-turn-step-by-step)
5. [How the proof is built (page X, lines Y–Z)](#5-how-the-proof-is-built-page-x-lines-yz)
6. [Isolation: why contexts never mix](#6-isolation-why-contexts-never-mix)
7. [Data model](#7-data-model)
8. [LLM fallback with circuit breaker](#8-llm-fallback-with-circuit-breaker)

---

## 1. Architecture

```mermaid
flowchart LR
    user([User's browser])

    subgraph FE["Next.js frontend :3000"]
        ui["Chat UI<br/>sessions · uploads · proof cards · PDF viewer"]
        proxy["/api/* rewrite<br/>(same-origin, httpOnly cookie,<br/>55 MB bodies, 180 s idle)"]
    end

    subgraph BE["FastAPI backend :8000"]
        auth["Auth + ownership guards<br/>JWT → user, 404 on foreign IDs"]
        docs["Documents API<br/>upload · list · file · delete"]
        chat["Chat API (SSE)"]
        ingest["Ingestion worker<br/>parse → OCR → clean → chunk → embed"]
        rag["RAG service<br/>plan queries → multi-query hybrid search → rank fusion → answer → verify"]
        models["Local models (CPU, fastembed)<br/>e5-small int8 · BM25 · MiniLM reranker"]
    end

    subgraph Stores["Storage"]
        sqlite[("SQLite<br/>users · sessions · documents<br/>chunks + line maps · messages")]
        qdrant[("Qdrant<br/>dense + sparse vectors<br/>tenant payload: user_id, session_id")]
        files[("Files<br/>uploads/{user}/{session}/{doc}")]
    end

    llm{{"LLM routers (5 free quota pools)<br/>answers: Gemini 3.5 Flash → Flash-Lite → Groq gpt-oss-120b → qwen3.8-27b → gpt-oss-20b<br/>query planning: gpt-oss-20b → qwen3.8-27b → Flash-Lite"}}

    user --> ui --> proxy --> auth
    auth --> docs & chat
    docs --> files
    docs -. background task .-> ingest
    ingest --> models
    ingest --> sqlite & qdrant
    ingest -. summary .-> llm
    chat --> rag
    rag --> models
    rag --> qdrant & sqlite
    rag --> llm
```

## 2. Ingestion: from upload to searchable chunks

```mermaid
flowchart TD
    A["POST /sessions/{id}/documents"] --> B{"Owned session?<br/>type in pdf/docx/epub/txt/md?<br/>size ≤ 50 MB?"}
    B -- no --> X["404 / 415 / 413"]
    B -- yes --> C["Save file to uploads/{user}/{session}/{doc}<br/>row status = pending → respond 201"]
    C --> D["Background: status = processing"]
    D --> E{"File type"}
    E -- PDF --> F["PyMuPDF: every text line with<br/>page, line number, bbox, font size"]
    F --> G{"Page has < 20 chars<br/>of text?"}
    G -- yes --> H["Parallel Tesseract OCR: 6 worker processes,<br/>300 dpi, 30 s cap per page (eng+fra+ara)<br/>junk-line filter, digit fix '$1o' → '$10'"]
    G -- no --> I
    H --> I["Cleaner: drop running headers (incl. alternating<br/>even/odd), footers and page numbers in the 10% margins,<br/>lone bullet glyphs; renumber body lines from 1;<br/>capture printed page numbers (PDF labels or footer digits)"]
    E -- DOCX --> J["python-docx: paragraph N"]
    E -- EPUB --> K["ebooklib: chapter C, paragraph N"]
    E -- TXT/MD --> L["real file line numbers"]
    I & J & K & L --> M["Chunker: headings start chunks,<br/>~400 tokens, ~60 overlap, de-hyphenation (- ‐ ‑ soft)<br/>+ line_map: char offset → page, line, bbox"]
    M --> N["SQLite: chunks rows (text + line_map)"]
    N --> O["Embed locally: 'passage: title › section + text'<br/>dense e5-small (384-d) + sparse BM25"]
    O --> P["Qdrant upsert, payload =<br/>user_id, session_id, document_id, chunk_id"]
    P --> Q["status = ready (searchable now)"]
    Q --> R["Optional: LLM writes a 2–3 sentence summary"]
    D -. any error .-> Z["status = failed + readable error"]
    D -. "progress % + stage note<br/>(OCR n/total, indexing n/total)" .-> UI(["UI progress bar, polled every 2 s"])
```

## 3. Document status lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: upload accepted
    pending --> processing: background task starts
    processing --> ready: chunks indexed in Qdrant
    processing --> failed: unsupported / no text / error
    ready --> [*]: document or session deleted
    failed --> [*]: document or session deleted
    note right of ready
        The UI polls every 2 s while any
        document is pending or processing
    end note
```

## 4. A chat turn, step by step

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant UI as Next.js UI
    participant API as FastAPI /chat
    participant DB as SQLite
    participant P as Planner LLM (light chain)
    participant Q as Qdrant
    participant R as Reranker (local)
    participant L as Answer LLM chain

    U->>UI: "Who is the narrator and what is his job?"
    UI->>API: POST /sessions/{id}/chat (cookie)
    API->>DB: session WHERE id=? AND user_id=me (else 404)
    API->>DB: this session's ready documents,<br/>last 6 turns + rolling summary
    API-->>UI: status: understanding
    API->>P: titles + history + question → JSON plan
    P-->>API: standalone question + 2-3 queries phrased like the book<br/>("I'm a forensic psychotherapist", "my name is")
    API-->>UI: status: searching
    loop each planned query
        API->>Q: hybrid (dense + BM25 → RRF)<br/>must-filter user_id AND session_id
    end
    API->>API: fuse the result lists (RRF), top 40
    API->>DB: chunk texts WHERE id IN … AND session_id=? AND user_id=?
    API->>R: cross-encoder scores (index/contents pages −3)
    API->>API: fuse retrieval rank + rerank rank → top 8,<br/>add neighbours within a 4k-token budget
    API-->>UI: status: answering
    API->>L: numbered excerpts + question → JSON {found, answer, evidence[n, quote]}
    L-->>API: answer with [n] + quotes
    API-->>UI: status: verifying
    API->>API: locate every quote (claimed excerpt first, then all),<br/>"…" fragments, fuzzy ≥ 90 → page/lines/bboxes
    opt answer claimed but no quote verifies
        API->>L: repair: "copy exact sentences"
        L-->>API: new quotes (same strict check)
    end
    API-->>UI: tokens… then evidence event
    API->>DB: save messages + citations
    API-->>UI: done (which model answered)
    UI->>U: answer, chips [1], proof "page 16, lines 2–3: “MY NAME IS THEO FABER…”"
```

## 5. How the proof is built (page X, lines Y–Z)

The LLM only says *which excerpt* supports a claim and quotes it. Page and line numbers are always computed by our code, so the model can't hallucinate a location. If it invents a quote, the quote gets dropped.

```mermaid
flowchart LR
    subgraph Parse["At ingestion"]
        P1["PDF line: page 2, line 6<br/>bbox (72, 301, 515, 317)"] --> P2["chunk.text +=<br/>'Reconstruction took six years…'"]
        P2 --> P3["line_map row:<br/>[char_offset 412, page 2, line 6, bbox]"]
    end
    subgraph Answer["At answer time"]
        A1["LLM evidence:<br/>{n: 1, quote: 'financed by a special tax…'}"] --> A2{"Quote found verbatim?<br/>excerpt 1 first, then every excerpt shown<br/>exact → fuzzy ≥ 90 (case, spaces, quotes,<br/>hyphens, bullets normalised; '…' fragments<br/>each verified), span snapped to whole words"}
        A2 -- no --> A3["drop quote + its [1] marker<br/>none left → one repair request<br/>still none → 'couldn't find this'"]
        A2 -- yes --> A4["matched char span [s, e)"]
        A4 --> A5["line_map rows overlapping [s, e)"]
        A5 --> A6["page 229 (printed p. 205), lines 38–41<br/>quote = SOURCE text (not LLM's)<br/>boxes → PDF highlight"]
    end
    P3 -. stored in SQLite .-> A5
```

## 6. Isolation: why contexts never mix

Each layer can stop a leak on its own. The test suite (`tests/test_isolation.py`) was mutation-tested: when the Qdrant tenant filter is removed, the tests fail.

```mermaid
flowchart TD
    R["Request /sessions/{sid}/…"] --> L1["① Identity from signed JWT cookie only<br/>(never from body/query)"]
    L1 --> L2["② get_owned_session: WHERE id=sid AND user_id=me<br/>→ 404 if not yours (IDs can't be probed)"]
    L2 --> L3["③ VectorRepository is the only Qdrant client:<br/>every search/delete REQUIRES user_id + session_id<br/>→ must-filter on tenant payload indexes"]
    L3 --> L4["④ Results re-checked: payload.session_id == sid,<br/>chunk rows loaded WHERE session_id=sid AND user_id=me"]
    L4 --> L5["⑤ Optional document filter: ids intersected<br/>with this session's documents"]
    L5 --> L6["⑥ Prompt rebuilt from scratch per request:<br/>only this session's history + summary, no global state"]
    L6 --> OK["Answer uses only this session's documents"]
    D["DELETE session"] --> D1["Qdrant delete-by-filter (user_id+session_id)<br/>+ files folder + FK-cascaded rows"]
```

## 7. Data model

```mermaid
erDiagram
    USER ||--o{ SESSION : owns
    SESSION ||--o{ DOCUMENT : contains
    SESSION ||--o{ MESSAGE : has
    SESSION ||--o| SESSION_SUMMARY : "rolling memory"
    DOCUMENT ||--o{ CHUNK : "split into"
    CHUNK ||--|| QDRANT_POINT : "indexed as"

    USER {
        string id PK
        string username UK
        string password_hash
    }
    SESSION {
        string id PK
        string user_id FK
        string title
    }
    DOCUMENT {
        string id PK
        string session_id FK
        string user_id FK
        string filename
        string layout "page_line | paragraph | chapter_paragraph | line"
        string status "pending | processing | ready | failed"
        int page_count
        int ocr_pages
        string summary
    }
    CHUNK {
        string id PK
        string document_id FK
        string session_id
        string user_id
        int ord
        string section
        int page_start
        int line_start
        int page_end
        int line_end
        json line_map "char offset to page, line, bbox"
        text text
    }
    MESSAGE {
        int id PK
        string session_id FK
        string role
        text content
        json citations
    }
    SESSION_SUMMARY {
        string session_id PK
        text summary
        int upto_message_id
    }
    QDRANT_POINT {
        uuid id "= chunk id"
        vector dense "e5-small 384-d"
        sparse bm25 "IDF modifier"
        keyword user_id "tenant index"
        keyword session_id "tenant index"
        keyword document_id
    }
```

## 8. LLM fallback across free quotas

Free tiers rate-limit **per model**, so each model is its own quota pool. A model that fails is skipped for 60 s (circuit breaker). If every model is throttled, the router waits 6 s and tries one more full round before telling the user to retry. Query planning uses a separate light chain, so it doesn't spend the answer models' quota.

```mermaid
flowchart LR
    subgraph Answer["Answer chain"]
        direction LR
        A1["gemini-3.5-flash"] -->|429/5xx/413/timeout| A2["gemini-3.5-flash-lite"] --> A3["groq gpt-oss-120b"] --> A4["groq qwen3.8-27b"] --> A5["groq gpt-oss-20b"]
    end
    subgraph Plan["Planner chain"]
        direction LR
        P1["groq gpt-oss-20b"] --> P2["groq qwen3.8-27b"] --> P3["gemini-3.5-flash-lite"]
    end
    Q["LLM call"] --> O["order: healthy first,<br/>failed-in-last-60s last"] --> Answer
    Answer -->|all throttled| W["wait 6 s, one more round"] -->|still throttled| E["'free quotas in use, press Retry'"]
    Answer -->|ok| D["text + model name"]
```
