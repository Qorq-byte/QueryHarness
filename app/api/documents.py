"""Manage uploaded documents by stable parent ID within the current tenant."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth.tenant import get_current_tenant_id
from app.db.runtime import temporary_gate
from app.knowledge.retrieval.document_store import DocumentStore
from app.models.rag_document import Document

router = APIRouter()
_VALID_CONTENT_TYPES = {"user_guide", "best_practice", "sql_style", "faq"}


class DocumentUploadRequest(BaseModel):
    """An explicit ID updates one existing upload, and may change its title."""

    doc_id: str | None = Field(default=None, min_length=1)
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1)
    content_type: str = Field(default="user_guide")
    domain: str | None = None
    language: str = "zh"
    keywords: list[str] = Field(default_factory=list)


@contextmanager
def _documents() -> Iterator[DocumentStore]:
    from app.rag import get_document_store

    try:
        yield get_document_store()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Document index unavailable") from exc


def _existing(store: DocumentStore, doc_id: str) -> dict[str, Any]:
    rows, count = store.list_documents(doc_id=doc_id, limit=2)
    if not count:
        raise HTTPException(status_code=404, detail="Document not found")
    if count != 1 or rows[0]["source"] != "uploaded":
        raise HTTPException(status_code=409, detail="Cannot replace this document")
    return rows[0]


def _upload_id(store: DocumentStore, body: DocumentUploadRequest) -> str:
    """Find the full (domain, title) pair, including historical title-derived IDs."""
    domain = body.domain or ""
    rows, count = store.list_documents(title=body.title, domain=domain, limit=2)
    if count > 1 and body.doc_id is None:
        raise HTTPException(status_code=409, detail="Ambiguous title. Supply a document ID.")
    if body.doc_id is not None:
        existing = _existing(store, body.doc_id)
        if existing["domain"] != domain:
            raise HTTPException(status_code=409, detail="Document domain cannot change")
        if any(row["doc_id"] != body.doc_id for row in rows):
            raise HTTPException(status_code=409, detail="Document title already exists")
        return body.doc_id
    if rows:
        return str(_existing(store, rows[0]["doc_id"])["doc_id"])
    return f"doc_{uuid4().hex}"


@router.post("/documents/upload", status_code=201)
async def upload_document(body: DocumentUploadRequest) -> dict[str, Any]:
    """Upload or replace Markdown and all chunks as one logical operation."""
    if body.content_type not in _VALID_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid content_type")
    if not body.title.strip() or not body.content.strip():
        raise HTTPException(status_code=422, detail="A nonempty title and content are required")
    async with temporary_gate(("document-write", get_current_tenant_id())):
        with _documents() as store:
            doc_id = _upload_id(store, body)
            doc = Document(doc_id=doc_id, source="uploaded", **body.model_dump(exclude={"doc_id"}))
            chunks = await store.index_document(doc)
            return {
                "status": "indexed",
                "doc_id": doc_id,
                "title": body.title,
                "domain": body.domain,
                "content_type": body.content_type,
                "chunks_indexed": chunks,
                "uploaded_at": datetime.now(UTC).isoformat(),
            }


@router.get("/documents")
async def list_documents(
    domain: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    """List parent documents, retaining the original chunk stats field."""
    with _documents() as store:
        rows, total = store.list_documents(limit=limit, offset=offset, domain=domain or None)
        return {
            "status": "ok", "stats": store.stats(), "documents": rows,
            "total": total, "limit": limit, "offset": offset,
        }


@router.get("/documents/search")
async def search_documents(
    q: Annotated[str, Query(min_length=1, max_length=2000)],
    domain: str | None = None,
    top_k: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict[str, Any]:
    """Search chunks with both the original parent ID and the matching chunk ID."""
    if not q.strip():
        raise HTTPException(status_code=422, detail="A nonempty search query is required")
    with _documents() as store:
        hits = await store.search(q.strip(), domain=domain or None, top_k=top_k)
        results = [
            {
                "doc_id": hit.parent_doc_id or hit.doc_id,
                "chunk_id": hit.doc_id,
                "title": hit.title,
                "domain": hit.domain,
                "content_type": hit.content_type,
                "content": hit.content,
                "chunk_index": hit.chunk_index,
                "rrf_score": hit.rrf_score,
            }
            for hit in hits
        ]
        return {"results": results, "total": len(results)}


@router.delete("/documents/{doc_id:path}")
async def delete_document(doc_id: str) -> dict[str, Any]:
    """The path converter supports older identifiers containing slashes."""
    async with temporary_gate(("document-write", get_current_tenant_id())):
        with _documents() as store:
            _existing(store, doc_id)
            store.delete_document(doc_id)
            return {"status": "deleted", "doc_id": doc_id}
