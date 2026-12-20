"""No network calls. Real on-disk compatibility and local embedding client contracts."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config.settings import settings
from app.knowledge.retrieval import embedding
from app.knowledge.retrieval.lancedb_store import LanceDBStore
from app.knowledge.retrieval.rrf_fusion import RRFFusion


def test_versioned_adoption_validates_even_empty_tenant_namespaces(tmp_path):
    original = LanceDBStore(4, str(tmp_path))
    original.ensure_namespace("documents_tenant_12")
    original.close()
    with pytest.raises(ValueError, match="dimension mismatch"):
        LanceDBStore(8, str(tmp_path), embedding_id="new").connect()
    assert not (tmp_path / "embedding-version.json").exists()
    assert LanceDBStore(4, str(tmp_path), embedding_id="known").count("documents_tenant_12") == 0


def test_unreadable_legacy_table_never_receives_version_stamp(tmp_path):
    folder = tmp_path / "metrics.lance"
    folder.mkdir()
    marker = folder / "keep"
    marker.write_bytes(b"unreadable legacy index")
    with pytest.raises(ValueError, match="new directory"):
        LanceDBStore(4, str(tmp_path), embedding_id="new").connect()
    assert marker.read_bytes() == b"unreadable legacy index"
    assert not (tmp_path / "embedding-version.json").exists()
    with pytest.raises(ValueError, match="new directory"):
        LanceDBStore(4, str(tmp_path)).ensure_namespace("metrics")


def test_bad_manifest_is_never_rewritten(tmp_path):
    version = tmp_path / "embedding-version.json"
    version.write_bytes(b"{")
    with pytest.raises(ValueError, match="new directory"):
        LanceDBStore(8, str(tmp_path), embedding_id="new").connect()
    assert version.read_bytes() == b"{"


@pytest.mark.parametrize("usage", [{"total_tokens": 7}, SimpleNamespace(total_tokens=7), None])
async def test_openai_usage_order_and_owned_client_cleanup(monkeypatch, usage):
    dimension = embedding.OPENAI_EMBEDDING_DIM
    response = SimpleNamespace(data=[
        SimpleNamespace(index=1, embedding=[2.0] * dimension),
        SimpleNamespace(index=0, embedding=[1.0] * dimension),
    ], usage=usage)
    client = SimpleNamespace(
        embeddings=SimpleNamespace(create=AsyncMock(return_value=response)), close=AsyncMock(),
    )

    def local_client(**kwargs):
        assert kwargs["api_key"] == "offline-test"
        return client

    monkeypatch.setattr(embedding, "AsyncOpenAI", local_client)
    monkeypatch.setattr(embedding, "_OPENAI_AVAILABLE", True)
    monkeypatch.setenv("RAG_EMBEDDING_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(settings, "openai_api_key", "offline-test")
    provider = embedding.create_embedding_provider()
    result = await provider.embed(["one", "two"])
    assert [v[0] for v in result.vectors] == [1, 2]
    assert result.tokens_used == (7 if usage else 0)
    response.data[0].index = 0
    with pytest.raises(RuntimeError, match="indices"):
        await provider.embed(["one", "two"])
    await provider.aclose()
    await provider.aclose()
    client.close.assert_awaited_once()


@pytest.mark.parametrize("cancel", [True, False])
async def test_ollama_bounded_workers_join_peers_after_failure(monkeypatch, cancel):
    client = SimpleNamespace(aclose=AsyncMock())
    provider = embedding.OllamaEmbeddingProvider(dimension=2, client=client)
    entered, started, finished = asyncio.Event(), [], []

    async def work(text):
        started.append(text)
        if len(started) == provider.MAX_CONCURRENCY:
            entered.set()
        try:
            if text == "0" and not cancel:
                await entered.wait()
                raise RuntimeError("synthetic rejection")
            await asyncio.Event().wait()
        finally:
            finished.append(text)

    monkeypatch.setattr(provider, "_embed_one", work)
    task = asyncio.create_task(provider.embed([str(i) for i in range(250)]))
    await asyncio.wait_for(entered.wait(), timeout=3)
    if cancel:
        task.cancel()
    with pytest.raises(asyncio.CancelledError if cancel else RuntimeError):
        await task
    assert len(started) == provider.MAX_CONCURRENCY and sorted(finished) == sorted(started)
    await provider.aclose()
    client.aclose.assert_not_awaited()


async def test_owned_ollama_client_closes_once(monkeypatch):
    client = SimpleNamespace(aclose=AsyncMock())
    monkeypatch.setattr("httpx.AsyncClient", lambda **kwargs: client)
    provider = embedding.OllamaEmbeddingProvider(dimension=2)
    assert await provider._get_client() is client
    await provider.aclose()
    await provider.aclose()
    client.aclose.assert_awaited_once()


@pytest.mark.parametrize("alpha,expected", [(0, "sparse"), (1, "dense")])
def test_disabled_sources_do_not_contribute_metadata_or_zero_score_rows(alpha, expected):
    dense = [{"doc_id": "common", "body": "dense"}, {"doc_id": "dense"}]
    sparse = [{"doc_id": "common", "body": "sparse"}, {"doc_id": "sparse"}]
    rows = RRFFusion(alpha=alpha).fuse(dense, sparse)
    assert [row["doc_id"] for row in rows] == ["common", expected]
    assert all(row["rrf_score"] > 0 for row in rows)
    assert rows[0]["body"] == expected


@pytest.mark.parametrize("provider", ["openai", "unknown-provider"])
def test_configuration_error_does_not_select_an_unrequested_mock(monkeypatch, provider):
    monkeypatch.setenv("RAG_EMBEDDING_PROVIDER", provider)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(settings, "openai_api_key", None)
    with pytest.raises(ValueError):
        embedding.create_embedding_provider()
