"""Process-wide singletons (vector repo, reranker), overridable in tests."""

from functools import lru_cache

from app.config import get_settings
from app.rag.reranker import CrossEncoderReranker, NoopReranker, Reranker
from app.rag.vector_repo import VectorRepository
from app.services.cleanup import register_purge_hook

_vector_override: VectorRepository | None = None
_reranker_override: Reranker | None = None


def set_overrides(vector: VectorRepository | None = None, reranker: Reranker | None = None) -> None:
    global _vector_override, _reranker_override
    _vector_override, _reranker_override = vector, reranker


@lru_cache
def _default_vector() -> VectorRepository:
    from qdrant_client import QdrantClient

    from app.rag.embeddings import FastEmbedder

    s = get_settings()
    repo = VectorRepository(
        QdrantClient(url=s.qdrant_url, timeout=60),
        s.qdrant_collection,
        FastEmbedder(s.dense_model, s.sparse_model, str(s.models_dir), s.dense_model_file),
    )
    repo.ensure_collection()
    return repo


@lru_cache
def _default_reranker() -> Reranker:
    s = get_settings()
    return (
        CrossEncoderReranker(s.rerank_model, str(s.models_dir))
        if s.rerank_enabled
        else NoopReranker()
    )


def get_vector_repo() -> VectorRepository:
    return _vector_override or _default_vector()


def get_reranker() -> Reranker:
    return _reranker_override or _default_reranker()


def _purge_vectors(*, user_id: str, session_id: str) -> None:
    get_vector_repo().delete_session(user_id=user_id, session_id=session_id)


register_purge_hook(_purge_vectors)
