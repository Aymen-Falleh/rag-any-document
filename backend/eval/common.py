import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API = os.environ.get("EVAL_API", "http://localhost:8000")
BOOKS_DIR = Path(os.environ.get("EVAL_BOOKS_DIR", ROOT / "test_documents"))
DB_PATH = Path(os.environ.get("EVAL_DB", ROOT / "data" / "app.db"))
STATE = Path(__file__).parent / ".state.json"  # gitignored: eval user + session ids
RESULTS = Path(__file__).parent / "results"  # gitignored


def load_state() -> dict:
    return json.loads(STATE.read_text())
