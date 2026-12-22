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
        proxy["/api/* rewrite<br/>(same-origin, httpOnly cookie)"]
    end

    subgraph BE["FastAPI backend :8000"]
        auth["Auth + ownership guards<br/>JWT → user, 404 on foreign IDs"]
        docs["Documents API<br/>upload · list · file · delete"]
        chat["Chat API (SSE)"]
        ingest["Ingestion worker<br/>parse → OCR → clean → chunk → embed"]
        rag["RAG service<br/>condense → hybrid search → rerank → answer → verify"]
        models["Local models (CPU, fastembed)<br/>e5-small int8 · BM25 · MiniLM reranker"]
    end

    subgraph Stores["Storage"]
        sqlite[("SQLite<br/>users · sessions · documents<br/>chunks + line maps · messages")]
        qdrant[("Qdrant<br/>dense + sparse vectors<br/>tenant payload: user_id, session_id")]
        files[("Files<br/>uploads/{user}/{session}/{doc}")]
    end

    llm{{"LLM router<br/>Gemini 3.5 Flash → Flash-Lite → Groq gpt-oss-120b"}}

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
    G -- yes --> H["Tesseract OCR on that page<br/>(eng+fra+ara), keeps line bboxes"]
    G -- no --> I
    H --> I["Cleaner: drop running headers/footers<br/>and page numbers in top/bottom 10% margin,<br/>renumber body lines from 1"]
    E -- DOCX --> J["python-docx: paragraph N"]
    E -- EPUB --> K["ebooklib: chapter C, paragraph N"]
    E -- TXT/MD --> L["real file line numbers"]
    I & J & K & L --> M["Chunker: headings start chunks,<br/>~400 tokens, ~60 overlap, de-hyphenation<br/>+ line_map: char offset → page, line, bbox"]
    M --> N["SQLite: chunks rows (text + line_map)"]
    N --> O["Embed locally: 'passage: title › section + text'<br/>dense e5-small (384-d) + sparse BM25"]
    O --> P["Qdrant upsert, payload =<br/>user_id, session_id, document_id, chunk_id"]
    P --> Q["status = ready (searchable now)"]
    Q --> R["Optional: LLM writes a 2–3 sentence summary"]
    D -. any error .-> Z["status = failed + readable error"]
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
    participant L as LLM router
    participant Q as Qdrant
    participant R as Reranker (local)

    U->>UI: "And how was the reconstruction paid for?"
    UI->>API: POST /sessions/{id}/chat (cookie)
    API->>DB: session WHERE id=? AND user_id=me (else 404)
    API->>DB: this session's ready documents,<br/>last 6 turns + rolling summary
    API-->>UI: status: understanding
    API->>L: condense follow-up → standalone query
    L-->>API: "How was the reconstruction after the storm paid for?"
    API-->>UI: status: searching
    API->>Q: hybrid query (dense + BM25 → RRF)<br/>filter must: user_id AND session_id
    Q-->>API: top 30 chunk ids (re-checked tenant)
    API->>DB: load chunk texts WHERE id IN … AND session_id=?
    API->>R: rerank → top 6, add neighbour chunks within 6k-token budget
    API-->>UI: status: answering
    API->>L: numbered excerpts + question → JSON {answer, evidence[n, quote]}
    L-->>API: answer with [1] + quote
    API-->>UI: status: verifying
    API->>API: find each quote in its chunk (exact, then fuzzy ≥ 90)<br/>map span → page/lines/bboxes, drop unverifiable
    API-->>UI: tokens… then evidence event
    API->>DB: save user + assistant messages (with citations)
    API-->>UI: done (provider used)
    opt history > 12 turns
        API->>L: fold oldest turns into rolling summary
    end
    UI->>U: answer, chips [1], proof card "page 2, lines 6–7: “…”"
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
        A1["LLM evidence:<br/>{n: 1, quote: 'financed by a special tax…'}"] --> A2{"Quote found in excerpt 1?<br/>exact → fuzzy ≥ 90<br/>(case, spaces, quotes normalised)"}
        A2 -- no --> A3["drop quote + its [1] marker<br/>none left → 'couldn't find this'"]
        A2 -- yes --> A4["matched char span [s, e)"]
        A4 --> A5["line_map rows overlapping [s, e)"]
        A5 --> A6["page 2, lines 6–7<br/>quote = SOURCE text (not LLM's)<br/>boxes → PDF highlight"]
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

## 8. LLM fallback with circuit breaker

Free tiers return 429 and 503 often. A provider that fails is skipped for 60 s, so one overloaded model doesn't add a timeout to every request.

```mermaid
flowchart LR
    Q["LLM call"] --> O["Order providers:<br/>healthy first, cooling-down last"]
    O --> G1["gemini-3.5-flash"]
    G1 -- "ok" --> Done["return text + provider name"]
    G1 -- "429 / 5xx / 404 / timeout (30 s)" --> C1["mark down for 60 s"] --> G2["gemini-3.5-flash-lite"]
    G2 -- ok --> Done
    G2 -- fail --> C2["mark down 60 s"] --> G3["groq: openai/gpt-oss-120b"]
    G3 -- ok --> Done
    G3 -- fail --> E["'AI providers busy' event to UI"]
```
