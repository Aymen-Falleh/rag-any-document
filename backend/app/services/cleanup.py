"""Delete everything that belongs to a session: vectors, files, rows."""

import shutil

from sqlmodel import Session

from app.config import get_settings
from app.models import ChatSession

# Hooks run before rows are deleted (e.g. Qdrant delete-by-filter). Registered by
# the vector layer so this module has no hard dependency on Qdrant.
_purge_hooks: list = []


def register_purge_hook(fn) -> None:
    _purge_hooks.append(fn)


def purge_session(db: Session, sess: ChatSession) -> None:
    for hook in _purge_hooks:
        hook(user_id=sess.user_id, session_id=sess.id)
    folder = get_settings().uploads_dir / sess.user_id / sess.id
    shutil.rmtree(folder, ignore_errors=True)
    db.delete(sess)  # FK cascades remove documents, chunks, messages, summary
    db.commit()
