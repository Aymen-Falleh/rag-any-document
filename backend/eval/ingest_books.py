"""Register an eval user, create one session per book, upload it, time ingestion.

uv run python -m eval.ingest_books            # all books
uv run python -m eval.ingest_books ddia astro # some
"""

import json
import sys
import time

import httpx

from eval.common import API, BOOKS_DIR, STATE
from eval.questions import BOOKS


def main() -> None:
    c = httpx.Client(base_url=API, timeout=600)
    user = "eval_" + str(int(time.time()))[-6:]
    c.post("/auth/register", json={"username": user, "password": "password123"}).raise_for_status()
    state = {"user": user, "token": c.cookies.get("access_token"), "books": {}}
    for key in sys.argv[1:] or BOOKS:
        fn = BOOKS[key]
        sid = c.post("/sessions", json={"title": key}).json()["id"]
        t = time.time()
        with open(BOOKS_DIR / fn, "rb") as f:
            d = c.post(f"/sessions/{sid}/documents", files={"file": (fn, f)}).json()
        while d["status"] not in ("ready", "failed"):
            time.sleep(3)
            d = c.get(f"/sessions/{sid}/documents/{d['id']}").json()
        dt = time.time() - t
        print(
            f"{key:7} {d['status']:6} pages={d['page_count']:4} ocr={d['ocr_pages']:4} {dt:7.1f}s err={d['error']}",
            flush=True,
        )
        state["books"][key] = {
            "sid": sid,
            "doc": d["id"],
            "secs": round(dt, 1),
            "status": d["status"],
        }
        STATE.write_text(json.dumps(state, indent=1))


if __name__ == "__main__":
    main()
