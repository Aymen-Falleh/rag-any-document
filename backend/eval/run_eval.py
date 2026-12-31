"""Ask every book its questions through the real API (like a reader) and score:
facts in the answer, proof location (cited page in ground truth, or the verified quote
states a required fact), latency and which LLM answered.

    uv run python -m eval.run_eval [book ...]
"""

import json
import re
import sqlite3
import statistics
import sys
import time

import httpx

from eval.common import API, DB_PATH, RESULTS, load_state
from eval.questions import Q

state = load_state()
db = sqlite3.connect(DB_PATH)


def gt_pages(doc, rx):
    pages = set()
    r = re.compile(rx, re.IGNORECASE)
    for text, lm in db.execute("select text, line_map_json from chunk where document_id=?", (doc,)):
        lm = json.loads(lm)
        text = text.replace("\n", " ")  # same length: offsets stay valid
        for m in r.finditer(text):
            rows = [x for x in lm if x[0] <= m.end()]
            starts = [x for x in lm if x[0] <= m.start()]
            for x in starts[-1:] + rows[-1:]:
                pages.add(x[1])
    return pages


c = httpx.Client(base_url=API, timeout=300, cookies={"access_token": state["token"]})
books = sys.argv[1:] or list(Q)
results = []
for book in books:
    sid, doc = state["books"][book]["sid"], state["books"][book]["doc"]
    for item in Q[book]:
        q, facts, gt = item[0], item[1], item[2]
        t = time.time()
        with c.stream("POST", f"/sessions/{sid}/chat", json={"message": q}) as r:
            evs = [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]
        dt = time.time() - t
        ans = "".join(e["text"] for e in evs if e["type"] == "token") or next(
            (e["message"] for e in evs if e["type"] == "error"), ""
        )
        ev = next((e["items"] for e in evs if e["type"] == "evidence"), [])
        query = next((e.get("query") for e in evs if e.get("stage") == "searching"), "")
        prov = next((e.get("provider") for e in evs if e["type"] == "done"), None)
        facts_ok = all(re.search(f, ans, re.IGNORECASE) for f in facts)
        if gt is None:
            loc_ok = not ev
        else:
            gp = gt_pages(doc, gt)
            cited = {p for e in ev for p in range(e["page_start"], e["page_end"] + 1)}
            # fair: proof is correct if it sits on a ground-truth page OR the verified
            # quote itself states one of the required facts
            quote_states_fact = any(
                re.search(f, e["quote"], re.IGNORECASE) for e in ev for f in facts
            )
            loc_ok = bool(cited & gp) or quote_states_fact
        ok = facts_ok and loc_ok
        results.append(
            {
                "book": book,
                "q": q,
                "ok": ok,
                "facts": facts_ok,
                "loc": loc_ok,
                "secs": round(dt, 1),
                "provider": prov,
                "answer": ans,
                "query": query,
                "evidence": [(e["location"], e["quote"][:160]) for e in ev],
                "gt_pages": sorted(gt_pages(doc, gt))[:12] if gt else None,
            }
        )
        mark = "PASS" if ok else "FAIL"
        print(
            f"[{mark}] {book:6} facts={facts_ok!s:5} loc={loc_ok!s:5} {dt:5.1f}s {prov}  Q: {q}",
            flush=True,
        )
        if not ok:
            print(
                f"        A: {ans[:300]}\n        cited: {[x[0] for x in results[-1]['evidence']]}  gt_pages: {results[-1]['gt_pages']}  query: {query}",
                flush=True,
            )
        time.sleep(2)
RESULTS.mkdir(exist_ok=True)
tag = time.strftime("%Y%m%d_%H%M%S")
(RESULTS / f"eval_{tag}.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
n = len(results)
p = sum(r["ok"] for r in results)
print(
    f"\nSCORE {p}/{n}  facts {sum(r['facts'] for r in results)}/{n}  location {sum(r['loc'] for r in results)}/{n}  median latency {statistics.median(r['secs'] for r in results)}s  max {max(r['secs'] for r in results)}s  -> eval_{tag}.json"
)
