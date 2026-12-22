"""The ONLY module that talks to Qdrant.

Multi-tenancy: one collection, with `user_id` and `session_id` as tenant payload
indexes. Every read/delete goes through methods that *require* both IDs and
always build a `must` filter on them, so cross-tenant access cannot be expressed
by callers. Results are re-checked against the requested tenant before returning.
"""

import logging
import uuid
from dataclasses import dataclass

from qdrant_client import QdrantClient, models

from app.rag.embeddings import Embedder

log = logging.getLogger(__name__)

DENSE, SPARSE = "dense", "bm25"


@dataclass
class ChunkPoint:
    chunk_id: str
    document_id: str
    session_id: str
    user_id: str
    ord: int
    text: str  # text to embed (title/section prefixed)


@dataclass
class Hit:
    chunk_id: str
    document_id: str
    score: float


def _point_id(chunk_id: str) -> str:
    return str(uuid.UUID(hex=chunk_id))


def _tenant_filter(user_id: str, session_id: str, doc_ids: list[str] | None = None):
    if not user_id or not session_id:
        raise ValueError("user_id and session_id are required for every vector query")
    must = [
        models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id)),
        models.FieldCondition(key="session_id", match=models.MatchValue(value=session_id)),
    ]
    if doc_ids:
        must.append(models.FieldCondition(key="document_id", match=models.MatchAny(any=doc_ids)))
    return models.Filter(must=must)


class VectorRepository:
    def __init__(self, client: QdrantClient, collection: str, embedder: Embedder):
        self.client, self.collection, self.embedder = client, collection, embedder

    def ensure_collection(self) -> None:
        if self.client.collection_exists(self.collection):
            return
        self.client.create_collection(
            self.collection,
            vectors_config={
                DENSE: models.VectorParams(size=self.embedder.dim, distance=models.Distance.COSINE)
            },
            sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
        )
        for field in ("user_id", "session_id"):
            self.client.create_payload_index(
                self.collection,
                field,
                models.KeywordIndexParams(type=models.KeywordIndexType.KEYWORD, is_tenant=True),
            )
        self.client.create_payload_index(
            self.collection, "document_id", models.PayloadSchemaType.KEYWORD
        )

    def upsert(self, points: list[ChunkPoint], batch: int = 32, on_batch=None) -> None:
        for i in range(0, len(points), batch):
            if on_batch:
                on_batch(i, len(points))
            part = points[i : i + batch]
            dense, sparse = self.embedder.embed_passages([p.text for p in part])
            self.client.upsert(
                self.collection,
                points=[
                    models.PointStruct(
                        id=_point_id(p.chunk_id),
                        vector={
                            DENSE: d,
                            SPARSE: models.SparseVector(indices=s.indices, values=s.values),
                        },
                        payload={
                            "user_id": p.user_id,
                            "session_id": p.session_id,
                            "document_id": p.document_id,
                            "chunk_id": p.chunk_id,
                            "ord": p.ord,
                        },
                    )
                    for p, d, s in zip(part, dense, sparse, strict=True)
                ],
            )

    def search(
        self,
        *,
        user_id: str,
        session_id: str,
        query: str,
        limit: int = 30,
        prefetch: int = 30,
        doc_ids: list[str] | None = None,
    ) -> list[Hit]:
        flt = _tenant_filter(user_id, session_id, doc_ids)
        dense, sparse = self.embedder.embed_query(query)
        res = self.client.query_points(
            self.collection,
            prefetch=[
                models.Prefetch(query=dense, using=DENSE, filter=flt, limit=prefetch),
                models.Prefetch(
                    query=models.SparseVector(indices=sparse.indices, values=sparse.values),
                    using=SPARSE,
                    filter=flt,
                    limit=prefetch,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            query_filter=flt,
            limit=limit,
            with_payload=True,
        )
        hits = []
        for p in res.points:
            pl = p.payload or {}
            if pl.get("user_id") != user_id or pl.get("session_id") != session_id:
                log.error("Tenant mismatch from vector store dropped: %s", p.id)  # defense in depth
                continue
            hits.append(Hit(pl["chunk_id"], pl["document_id"], p.score))
        return hits

    def delete_session(self, *, user_id: str, session_id: str) -> None:
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(filter=_tenant_filter(user_id, session_id)),
        )

    def delete_document(self, *, user_id: str, session_id: str, document_id: str) -> None:
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(
                filter=_tenant_filter(user_id, session_id, [document_id])
            ),
        )
