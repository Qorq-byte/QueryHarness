"""Exercise public API projections missing from narrower module tests."""

import httpx

from app.api import create_app, feedback, learning, query, workflows
from app.auth.security import create_access_token
from app.db.connections import ConnectionFactory
from app.rag import engine
from tests.api_client import authenticated_client


async def test_registered_sqlite_catalog_and_pii_projection(test_sqlite_db, monkeypatch):
    for key in ("_connections", "_infos", "_offload_connections"):
        monkeypatch.setattr(ConnectionFactory, key, {})
    monkeypatch.setattr(engine, "_engine", None)
    headers = {"Authorization": f"Bearer {create_access_token(1, 'operator')}"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()),
        base_url="http://testserver/api/v1/",
        headers=headers,
    ) as client:
        body = {"db_type": "sqlite", "config": {"path": test_sqlite_db}, "alias": "fixture"}
        assert (await client.post("databases/test", json=body)).json()["status"] == "ok"
        assert (await client.get("databases")).json()["databases"] == []
        created = await client.post("databases/connect", json=body)
        db_id = created.json()["db_id"]
        try:
            assert len((await client.get("databases")).json()["databases"]) == 1
            catalogs = (await client.get(f"databases/{db_id}/catalogs")).json()
            assert catalogs["catalogs"] == [catalogs["current_database"]]
            pii = (await client.get(f"schema/{db_id}/pii-summary")).json()
            assert pii["db_id"] == db_id
            assert pii["total_pii_columns"] == sum(pii["by_type"].values())
        finally:
            await client.delete(f"databases/{db_id}")
        assert (await client.get("databases")).json()["databases"] == []


def test_candidate_alias_and_session_history_are_visible(monkeypatch):
    monkeypatch.setattr(query, "_SESSION_STORE", {})
    client = authenticated_client(create_app())
    response = client.post(
        "/api/v1/query/candidates", json={"nl_text": "list orders", "session_id": "fixture"}
    )
    assert response.status_code == 200
    assert response.json()["execution"] is None
    session = client.get("/api/v1/sessions/fixture").json()["session"]
    assert session["turns"][-1]["turn_id"] == response.json()["query_id"]
    assert client.get("/api/v1/sessions/fixture/versions").json()["total"] == 1
    models = client.get("/api/v1/settings/available-models").json()
    assert models["total"] == len(models["models"])


def test_local_trace_history_and_custom_template_boundaries(monkeypatch):
    monkeypatch.setattr(workflows, "_TRACE_STORE", [])
    monkeypatch.setattr(workflows, "_WORKFLOW_PLANS", [])
    workflows.record_trace("fixture", "success", 25)
    client = authenticated_client(create_app())
    base = "/api/v1/workflows"
    assert client.get(base + "/stats").json()["total_executions"] == 1
    assert client.get(base + "/traces").json()["total"] == 1
    assert client.get(base + "/fixture/history").json()["total"] == 1
    assert client.get(base + "/missing/history").status_code == 404
    payload = {"id": "test", "node_order": ["parse_nl"]}
    created = client.post(base + "/custom", json=payload)
    assert created.status_code == 201
    assert created.json()["workflow"]["query_executable"] is False
    assert client.get(base).json()["plans"][0]["id"] == "test"
    assert client.post(base + "/custom", json=payload).status_code == 409


def test_learning_projections_report_memory_and_missing_index(monkeypatch, tmp_path):
    import importlib
    from datetime import date

    from app.learning.feedback_collector import FeedbackCollector

    collector = FeedbackCollector(str(tmp_path / "feedback.sqlite"))
    collector_module = importlib.import_module("app.learning.feedback_collector")
    monkeypatch.setattr(collector_module, "feedback_collector", collector)
    monkeypatch.setattr(feedback, "get_store", lambda: None)
    monkeypatch.setattr(feedback, "_feedback_store", [{"id": "fixture", "rating": 4}])

    monkeypatch.setattr(learning, "_learning_store", {
        "query_pairs": [{"domain": "local", "nl_text": "test", "sql_text": "SELECT 1"}],
        "quality_trends": [{"date": date.today().isoformat(), "query_count": 3}],
    })
    monkeypatch.setattr(engine, "_engine", None)
    client = authenticated_client(create_app())
    try:
        assert client.get("/api/v1/feedback/stats").json()["avg_rating"] == 4
        assert client.get("/api/v1/feedback/recent").json()["records"][0]["id"] == "fixture"
        assert client.get("/api/v1/learning/query-pairs?domain=local").json()["total"] == 1
        assert client.get("/api/v1/learning/quality").json()["summary"]["total_queries"] == 3
        assert client.get("/api/v1/learning/rag/stats").json()["status"] == "error"
    finally:
        collector.close()
