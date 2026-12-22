"""Dense (multilingual-e5-small) + sparse (BM25) embeddings, run locally with fastembed."""

from dataclasses import dataclass
from functools import cached_property
from typing import Protocol


@dataclass
class SparseVec:
    indices: list[int]
    values: list[float]


class Embedder(Protocol):
    dim: int

    def embed_passages(self, texts: list[str]) -> tuple[list[list[float]], list[SparseVec]]: ...
    def embed_query(self, text: str) -> tuple[list[float], SparseVec]: ...


class FastEmbedder:
    """e5 models expect "passage: " / "query: " prefixes; BM25 gets the raw text."""

    def __init__(self, dense_model: str, sparse_model: str, cache_dir: str | None = None):
        self.dense_model_name = dense_model
        self.sparse_model_name = sparse_model
        self.cache_dir = cache_dir

    @cached_property
    def _dense(self):
        from fastembed import TextEmbedding

        supported = {m["model"] for m in TextEmbedding.list_supported_models()}
        if self.dense_model_name not in supported:
            from fastembed.common.model_description import ModelSource, PoolingType

            TextEmbedding.add_custom_model(
                model=self.dense_model_name,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=self.dense_model_name),
                dim=384,
                model_file="onnx/model.onnx",
            )
        return TextEmbedding(self.dense_model_name, cache_dir=self.cache_dir)

    @cached_property
    def _sparse(self):
        from fastembed import SparseTextEmbedding

        return SparseTextEmbedding(self.sparse_model_name, cache_dir=self.cache_dir)

    @cached_property
    def dim(self) -> int:
        return len(next(iter(self._dense.embed(["passage: x"]))))

    def embed_passages(self, texts):
        dense = [
            v.tolist() for v in self._dense.embed([f"passage: {t}" for t in texts], batch_size=16)
        ]
        sparse = [
            SparseVec(s.indices.tolist(), s.values.tolist()) for s in self._sparse.embed(texts)
        ]
        return dense, sparse

    def embed_query(self, text):
        dense = next(iter(self._dense.embed([f"query: {text}"]))).tolist()
        s = next(iter(self._sparse.query_embed(text)))
        return dense, SparseVec(s.indices.tolist(), s.values.tolist())
