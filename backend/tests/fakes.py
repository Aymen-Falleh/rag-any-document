import hashlib
import math
import re

from app.rag.embeddings import SparseVec

DIM = 128


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _h(tok: str) -> int:
    return int(hashlib.md5(tok.encode()).hexdigest()[:8], 16)


class HashEmbedder:
    """Deterministic bag-of-words embeddings: same words -> similar vectors."""

    dim = DIM

    def _dense(self, text):
        v = [0.0] * DIM
        for t in _tokens(text):
            v[_h(t) % DIM] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def _sparse(self, text):
        counts: dict[int, float] = {}
        for t in _tokens(text):
            counts[_h(t)] = counts.get(_h(t), 0) + 1.0
        return SparseVec(list(counts), list(counts.values()))

    def embed_passages(self, texts):
        return [self._dense(t) for t in texts], [self._sparse(t) for t in texts]

    def embed_query(self, text):
        return self._dense(text), self._sparse(text)
