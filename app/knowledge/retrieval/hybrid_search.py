"""Shared rank and scope rules for documents, schema metadata and domain metrics."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.knowledge.retrieval.bm25_index import BM25Index
from app.knowledge.retrieval.embedding import EmbeddingGenerator
from app.knowledge.retrieval.filters import literal
from app.knowledge.retrieval.lancedb_store import LanceDBStore
from app.knowledge.retrieval.rrf_fusion import RRFFusion


async def search_index(
    namespace: str,
    query: str,
    dense: LanceDBStore,
    sparse: BM25Index,
    embedding: EmbeddingGenerator,
    fusion: RRFFusion,
    *,
    top_k: int,
    language: str,
    domain: str | None = None,
    content_type: str | None = None,
    db_id: str | None = None,
    check_available: Callable[[str | None], None] | None = None,
) -> list[dict[str, Any]]:
    """Apply the same scope before both rankings. Keep fusion fixed across awaits."""
    if top_k <= 0:
        return []
    filters = {
        key: value
        for key, value in {"domain": domain, "content_type": content_type, "db_id": db_id}.items()
        if value or (key == "domain" and value == "")
    }
    limit = max(top_k * 2, 20)
    vectors: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    if check_available:
        check_available(db_id)
    if fusion.alpha > 0:
        vector = await embedding.embed_search_query(query)
        if check_available:
            check_available(db_id)
        if vector is None:
            # Shared HTTP embeddings are forbidden for other tenants.
            if fusion.alpha == 1:
                return []
            fusion = RRFFusion(k=fusion.k, alpha=0)
        else:
            where = " AND ".join(f"{key} = {literal(value)}" for key, value in filters.items())
            for row in dense.search(namespace, vector, top_k=limit, filter_expr=where or None):
                vectors.append({**row, "score": 1.0 / (1.0 + row.get("_distance", 1.0))})

    if fusion.alpha < 1:
        for match in sparse.search(
            namespace, query, top_k=limit, language=language, metadata_filter=filters,
        ):
            item = dict(match)
            metadata = item.pop("metadata", {})
            if isinstance(metadata, dict):
                item.update(metadata)
            words.append(item)
    return fusion.fuse(vectors, words, top_k=top_k)
