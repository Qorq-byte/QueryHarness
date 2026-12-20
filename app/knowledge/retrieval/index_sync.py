"""Coordinate tenant-local document and metric writes across SQLite and LanceDB."""

from __future__ import annotations

from typing import Any

from app.knowledge.retrieval.bm25_index import BM25Index
from app.knowledge.retrieval.filters import literal
from app.knowledge.retrieval.lancedb_store import LanceDBStore


def _ids(keys: set[str]) -> str:
    return ", ".join(literal(key) for key in sorted(keys))


def replace_records(
    dense: LanceDBStore,
    sparse: BM25Index,
    namespace: str,
    owners: set[str],
    records: list[dict[str, Any]],
    documents: list[dict[str, Any]],
    language: str = "auto",
    *,
    by_parent: bool = False,
) -> None:
    """Replace complete owners without an await between the two stores.

    Sparse changes participate in a SQLite transaction. Dense writes use a snapshot
    to compensate for insertion failures or a failed SQLite commit.
    """
    if not owners:
        return
    ids = {row["doc_id"] for row in records}
    if len(ids) != len(records) or ids != {row["doc_id"] for row in documents}:
        raise ValueError("Inconsistent document keys")
    table = dense.ensure_namespace(namespace)
    keys = _ids(owners)
    predicate = f"doc_id IN ({keys})"
    if by_parent:
        predicate = (
            f"(parent_doc_id IN ({keys}) OR "
            f"((parent_doc_id = '' OR parent_doc_id IS NULL) AND {predicate}))"
        )
        if ids and table.search().where(
            f"doc_id IN ({_ids(ids)}) AND NOT {predicate}"
        ).limit(1).to_list():
            raise ValueError("Chunk identifier belongs to another document")
    before = table.search().where(predicate).limit(None).to_list()
    changed = False
    try:
        with sparse.replace_rows(namespace, owners, documents, language, by_parent=by_parent):
            if before:
                changed = True
                dense.delete(namespace, predicate)
            if records:
                changed = True
                dense.insert(namespace, records)
    except Exception:
        if changed:
            dense.restore_records(namespace, predicate, before)
        raise
