"""Uploaded document identity and paired-index regression coverage."""

import asyncio
from urllib.parse import quote

import httpx
import pytest

from app.api import create_app, domains
from app.auth.security import create_access_token
from app.knowledge.retrieval.bm25_index import BM25Index
from app.knowledge.retrieval.document_store import DocumentStore
from app.knowledge.retrieval.embedding import EmbeddingGenerator, MockEmbeddingProvider
from app.knowledge.retrieval.lancedb_store import LanceDBStore
from app.knowledge.retrieval.metric_rag import MetricRAG
from app.knowledge.retrieval.rrf_fusion import RRFFusion
from app.models.rag_document import Document


@pytest.fixture
def indexes(tmp_path, monkeypatch):
    dense = LanceDBStore(16, str(tmp_path / "vectors"))
    sparse = BM25Index()
    embedding = EmbeddingGenerator(MockEmbeddingProvider(16))
    docs = DocumentStore(dense, sparse, embedding, RRFFusion(alpha=0),
                         max_chunk_tokens=40, overlap_tokens=5)
    metrics = MetricRAG(dense, sparse, embedding, RRFFusion(alpha=0))
    monkeypatch.setattr("app.rag.get_document_store", lambda: docs)
    monkeypatch.setattr("app.rag.get_metric_rag", lambda: metrics)
    yield docs, metrics
    sparse.close()
    dense.close()


@pytest.fixture
async def client(indexes):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()),
        base_url="http://testserver/api/v1/",
        headers={"Authorization": f"Bearer {create_access_token(1, 'test')}"},
    ) as http:
        yield http


async def test_distinct_titles_explicit_replacement_and_delete(client, indexes):
    docs, _ = indexes
    base = {"title": "a" * 90 + "/b", "content": "obsolete " * 80, "domain": "sales"}
    extra = {**base, "title": "a" * 90 + "/c", "content": "third"}
    bodies = [base, {**base, "domain": "operations"}, extra]
    responses = [await client.post("documents/upload", json=item) for item in bodies]
    assert [r.status_code for r in responses] == [201, 201, 201]
    ids = [r.json()["doc_id"] for r in responses]
    assert len(set(ids)) == 3
    assert all("/" not in key for key in ids)
    assert responses[0].json()["chunks_indexed"] > 1

    page = (await client.get("documents?limit=1&offset=1&domain=sales")).json()
    assert page["total"] == 2 and page["documents"][0]["doc_id"] == ids[2]
    assert "content" not in page["documents"][0]
    assert page["stats"] == docs.stats()

    for collision in bodies[1:]:
        attempt = await client.post("documents/upload", json={**collision, "doc_id": ids[0]})
        assert attempt.status_code == 409

    short = {**base, "content": "fresh quarter"}
    again = await client.post("documents/upload", json=short)
    assert again.json()["doc_id"] == ids[0] and again.json()["chunks_indexed"] == 1
    rename = await client.post("documents/upload", json={
        **short, "doc_id": ids[0], "title": "new/title",
    })
    assert rename.json()["doc_id"] == ids[0]
    assert await docs.search("obsolete", domain="sales") == []
    hits = (await client.get("documents/search?q=fresh&domain=sales&top_k=1")).json()
    assert hits["total"] == 1 and hits["results"][0]["doc_id"] == ids[0]
    assert hits["results"][0]["title"] == "new/title"
    chunk = quote(hits["results"][0]["chunk_id"], safe="")
    assert (await client.delete(f"documents/{chunk}")).status_code == 404
    assert (await client.delete(f"documents/{ids[0]}")).status_code == 200
    assert await docs.search("fresh", domain="sales") == []
    assert (await client.get("documents")).json()["total"] == 2
    assert docs.stats()["bm25_count"] == docs.stats()["lancedb_count"]


async def test_legacy_ids_survive_title_match_and_accept_path_delete(client, indexes):
    docs, _ = indexes
    key = "doc_guide/O'Reilly#2"
    await docs.index_document(Document(key, title="Legacy", content="obsolete"))
    response = await client.post("documents/upload", json={"title": "Legacy", "content": "new"})
    assert response.json()["doc_id"] == key
    assert (await client.delete(f"documents/{quote(key, safe='')}")).status_code == 200
    assert docs.stats() == {"lancedb_count": 0, "bm25_count": 0}


async def test_stale_ids_and_blank_requests_are_rejected(client):
    for path in ["documents?limit=0", "documents/search?q=%20", "documents/search?q=a&top_k=0"]:
        assert (await client.get(path)).status_code == 422
    body = {"title": "a", "content": "b", "doc_id": "doc_missing"}
    assert (await client.post("documents/upload", json=body)).status_code == 404
    assert (await client.get("documents")).json()["total"] == 0


async def test_dense_insert_failure_restores_both_backends(indexes, monkeypatch):
    docs, _ = indexes
    original = Document("saved", title="title", content="previous")
    await docs.index_document(original)

    def reject_new(namespace, rows):
        raise RuntimeError("failed write")

    monkeypatch.setattr(docs._lancedb, "insert", reject_new)
    with pytest.raises(RuntimeError, match="failed write"):
        await docs.index_document(Document("saved", content="uncommitted"))
    for alpha in (0, 1):
        docs.set_fusion(RRFFusion(alpha=alpha))
        assert (await docs.search("previous"))[0].content == "previous"
    assert docs.stats() == {"lancedb_count": 1, "bm25_count": 1}


async def test_domain_index_rename_quotes_delete_and_late_embed(indexes, monkeypatch):
    _, rag = indexes
    domain = "test_update_domain_metrics"
    await domains.create_domain(domains.DomainCreateRequest(name=domain))
    entered, resume = asyncio.Event(), asyncio.Event()
    embed = rag._embedding.embed

    async def delayed(texts):
        entered.set()
        await resume.wait()
        return await embed(texts)

    monkeypatch.setattr(rag._embedding, "embed", delayed)
    adding = asyncio.create_task(domains.add_glossary_term(
        domain, domains.TermAddRequest(term="O'Reilly", description="obsolete"),
    ))
    await asyncio.wait_for(entered.wait(), timeout=5)
    renaming = asyncio.create_task(domains.update_glossary_term(
        domain, "O'Reilly", domains.TermAddRequest(term="new", description="current"),
    ))
    await asyncio.sleep(0)
    assert not renaming.done()
    resume.set()
    assert (await adding)["rag_indexed"]
    assert (await renaming)["rag_indexed"]
    assert await rag.match_metrics("obsolete", domain=domain) == []
    assert rag.stats() == {"lancedb_count": 1, "bm25_count": 1}
    await domains.delete_glossary_term(domain, "new")
    assert rag.stats() == {"lancedb_count": 0, "bm25_count": 0}
    await domains.add_rule(domain, domains.RuleAddRequest(id="a'b", description="formula"))
    assert rag.stats() == {"lancedb_count": 1, "bm25_count": 1}
    assert (await domains.delete_domain(domain))["rag_indexed"]
    assert rag.stats() == {"lancedb_count": 0, "bm25_count": 0}


async def test_delayed_upload_cannot_resurrect_deleted_content(client, indexes, monkeypatch):
    docs, _ = indexes
    body = {"title": "one", "content": "previous"}
    first = await client.post("documents/upload", json=body)
    key = first.json()["doc_id"]
    original = docs._embedding.embed
    started, resume = asyncio.Event(), asyncio.Event()

    async def pending(texts):
        started.set()
        await resume.wait()
        return await original(texts)

    monkeypatch.setattr(docs._embedding, "embed", pending)
    update = asyncio.create_task(client.post("documents/upload", json={
        **body, "content": "replacement", "doc_id": key,
    }))
    await asyncio.wait_for(started.wait(), timeout=5)
    deletion = asyncio.create_task(client.delete(f"documents/{key}"))
    await asyncio.sleep(0)
    resume.set()
    assert (await update).status_code == 201
    assert (await deletion).status_code == 200
    assert docs.stats() == {"lancedb_count": 0, "bm25_count": 0}
