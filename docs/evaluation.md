# Evaluation on real books

The system was tested the way a reader would use it, on five real books covering different topics and different PDF problems. Each book was uploaded through the API into its own session, then asked questions. Every answer was scored automatically:

- **Facts**: does the answer contain the required facts?
- **Proof**: is a cited page one of the ground-truth pages, or does the verified quote itself state a required fact?
- **Latency**, and which LLM answered.

The harness lives in [`backend/eval/`](../backend/eval/README.md). The books are not in the repo.

## Books

| Book | Topic | Pages | What makes it hard | Ingestion |
|---|---|---|---|---|
| *Designing Data-Intensive Applications* (2nd ed.) | Software engineering | 673 | Technical vocabulary, U+2010 hyphenation, bullet glyphs, printed page numbers ≠ PDF pages | 253 s |
| *Astrophysics for People in a Hurry* | Science | 109 | Illustrated cover (OCR junk), numbers | 69 s |
| *The Silent Patient* | Fiction | 217 | Narrative, first-person narrator, characters | 78 s |
| *Atomic Habits* | Self-help | 797 | Many small pages, notes section that repeats key terms | 244 s |
| *Blink* | Psychology | 337 | **Fully scanned**: 335 pages OCR'd, old-style figures, alternating running headers | 388 s |

These times were measured on the dev laptop (Ryzen 7 3700U, 4 cores, no GPU, 5.8 GB RAM).

## Questions

There are 34 questions, 6–7 per book:
- Factual lookups ("Who discovered the CMB, and when?").
- Paraphrased questions ("Who is the narrator and what is his profession?", where the book says "I'm a forensic psychotherapist").
- Conceptual questions ("trade-offs between LSM-trees and B-trees").
- Follow-ups that need the conversation ("And if he watches them for only fifteen minutes?").
- A French question about an English book.
- One **out-of-scope trap** per book ("What is the capital of Australia?"), which must be refused rather than answered from the model's own knowledge.

## Results

| Run | Change | Score |
|---|---|---|
| 1 | Baseline | **Stream crashed** on question 3 (Groq HTTP 413) |
| 2 | 413 handled, tighter context | 26/34 |
| 3 | Query planner (multi-query retrieval) | 28/34 |
| 4 | top-8, index-page penalty, fairer grader | 31/34 |
| 5 | Retrieval + rerank rank fusion, ellipsis quotes | 32/34 |
| 6a | Quote repair, quotes searched across all excerpts | **33/34** (the only miss was a rate limit) |
| 6b–7b | Same, repeated to test stability | 30, 32, 21/34 (every miss was a rate limit, plus one weak-fallback answer) |

**Over the last four runs, 116 of 118 questions that a model actually answered (98.3%) were correct, with a verified page and line proof.** All four out-of-scope traps were refused in every run. 18 of 136 questions hit free-tier rate limits: those runs asked 68 questions back to back, after a day of testing had used most of the daily quotas.

**Retrieval benchmark** (`eval/bench_retrieval.py`, no LLM): the ground-truth passage was in the final top 8 for **28/28** questions with rank fusion. The English-only reranker on its own got 27/28.

## Problems found and fixed

| # | Found on | Problem | Fix |
|---|---|---|---|
| 1 | Blink | OCR projected at ~7 h for 337 pages; an illustrated cover took 80 s/page and produced ~1,900 junk words | Parallel OCR (6 processes, Tesseract single-threaded), 30 s cap per page, junk-line filter → **6.5 min** |
| 2 | Blink | `$1o million`, `’o2` (old-style figures) | 300 dpi instead of 200, plus a digit fix limited to tokens that already contain a digit |
| 3 | Blink | Running header "BLINK" mid-sentence: headers alternate between even and odd pages, so each appeared on < 50% of pages | Margin text repeated on 3+ pages counts as a header (headings exempt) |
| 4 | DDIA | "sys‐ tem": U+2010 hyphens weren't de-hyphenated | De-hyphenate `-`, `‐`, `‑` and soft hyphens |
| 5 | DDIA | A lone "•" counted as its own line, splitting sentences and shifting line numbers | Bullet-only lines dropped |
| 6 | DDIA | Citations said "page 229", but the printed book says 205 | Printed numbers come from PDF page labels or from footer digits (robust majority offset), shown as "page 229 (printed p. 205)" |
| 7 | All | Displayed quotes kept PDF line breaks; fuzzy matches clipped a letter ("n certain") | Quote shown on one line; fuzzy span anchored on the quote's first and last words, then snapped to whole words |
| 8 | Astro | Genuine quotes dropped because the model cited the wrong excerpt number, or shortened quotes with "…" | Search the claimed excerpt first, then all excerpts; verify each "…" fragment |
| 9 | Silent | "Who is the narrator?" → not found: the passage says "I'm a forensic psychotherapist" | **Query planner**: the LLM writes 2–3 queries phrased the way the book would say it; results fused with RRF |
| 10 | Atomic | Correct passage at retrieval rank 1 was demoted to 10th by the English-only reranker | Fuse retrieval rank with rerank rank instead of trusting the reranker alone |
| 11 | Blink | The book's index page matched "Millennium Challenge" and crowded out content | Index / contents chunks get a reranker penalty |
| 12 | All | Model sometimes returned an empty quote for a correct answer | One repair request ("copy exact sentences"), checked just as strictly |
| 13 | All | Groq free tier caps requests at 8k tokens/min → HTTP 413 crashed the stream | 413 → next provider; the stream never breaks; 4k-token excerpt budget |
| 14 | All | Back-to-back questions exhausted single-model quotas | 5 answer models + a separate light planner chain, circuit breaker, one retry round, Retry button in the UI |
| 15 | All | Big books showed "Reading…" for minutes | Live progress: "Reading scanned pages (OCR) n/total", "Indexing passages n/total" |
| 16 | Astro | Two minutes spent OCR'ing the cover | Covered by #1 (timeout + junk filter) |

Every fix has a regression test (`tests/test_real_book_fixes.py` and others): **61 backend tests**.

Recording the demo through the web page (the evaluation above calls the API directly) found two more, both in the Next.js proxy settings in `frontend/next.config.ts`. They were checked in the browser and have no automated test:

- **Uploads over 10 MB failed**, because the proxy cut the request body at 10 MB. The limit is now 55 MB, above the API's 50 MB.
- **Slow answers were dropped**, because the proxy closed a stream after 30 s of silence. It now waits 180 s.

The last check before release found one more: models sometimes group citations as `[2, 3]`, which could not be clicked, and unverified numbers in a group were not removed. Groups are now split and each number is checked (`tests/test_citations.py`).

## Known limitations

- **Free-tier quotas.** Under heavy use, every free model can be throttled at once. The UI then says so and offers Retry. Paid keys, or a local LLM on a machine with a GPU, would remove this.
- **Embedding speed on this CPU.** The int8 e5-small model runs at ~0.19 s per passage on a 4-core AVX2 laptop, so a 700-page book takes ~4 minutes. The int8 file targets AVX-512 VNNI CPUs, so the fp32 model may be as fast or faster on AVX2. That comparison was started but blocked by a slow Hugging Face download, so it is still to be measured.
- **Reranker is English-only.** French questions still work (multilingual embeddings plus rank fusion), but a multilingual cross-encoder would rerank them better.
- **Printed page numbers** appear only when the book prints them. Ebook-to-PDF conversions (*Astrophysics*, *Atomic Habits*, *The Silent Patient*) have none, so the PDF page is the only reference.
- **OCR word errors** remain in some places, e.g. Blink's "go percent" for "90 percent". Citations still point to the right page and lines, and the highlighted scan shows the real text.
- **Some cross-language questions miss.** While recording the demo, « Selon Darwin, qu'est-ce qui ferait s'effondrer sa théorie ? » was answered "not found" on both tries, although *On the Origin of Species* has the passage (PDF page 207: "my theory would absolutely break down"). In the run that was traced, the search query was still the original French question, so the planner had probably not reworded it.
- **Whole-book summary questions** ("summarize chapter 4") are answered from the 8 best passages, not the whole chapter.
