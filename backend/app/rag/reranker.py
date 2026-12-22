from functools import cached_property
from typing import Protocol


class Reranker(Protocol):
    def scores(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model: str, cache_dir: str | None = None):
        self.model_name, self.cache_dir = model, cache_dir

    @cached_property
    def _model(self):
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        return TextCrossEncoder(self.model_name, cache_dir=self.cache_dir)

    def scores(self, query, texts):
        return list(self._model.rerank(query, texts))


class NoopReranker:
    """Keeps retrieval order (used in tests or when reranking is disabled)."""

    def scores(self, query, texts):
        return [float(-i) for i in range(len(texts))]
