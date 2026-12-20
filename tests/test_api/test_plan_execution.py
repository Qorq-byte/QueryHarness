"""The query API executes plan templates with the same limits as request_query."""

from __future__ import annotations

import json

import pytest

from app.api import create_app, query
from app.config.settings import settings
from app.db.connections import ConnectionFactory, DatabaseType
from app.llm.router import LiteLLMRouter, RouterConfig
from app.workflow import plan_selection
from tests.api_client import authenticated_client


class ScriptedRouter(LiteLLMRouter):
    """Returns scripted completions and records every prompt."""

    def __init__(self, replies: list[str]) -> None:
        super().__init__(RouterConfig(), mock_mode=True)
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []
        self.temperatures: list[float] = []

    async def complete(self, messages, **kwargs):
        self.calls.append(messages)
        self.temperatures.append(kwargs.get("temperature"))
        text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return {"choices": [{"message": {"content": text}}]}


def stream_events(response):
    events = []
    event = ""
    for line in response.text.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            events.append((event, json.loads(line[5:])))
    return events


@pytest.fixture
async def plan_env(test_sqlite_db, monkeypatch, tmp_path):
    monkeypatch.setattr(ConnectionFactory, "_connections", {})
    monkeypatch.setattr(ConnectionFactory, "_infos", {})
    monkeypatch.setenv("DE_PLAN_HISTORY", str(tmp_path / "plan_history.db"))
    plan_selection.reset_runtime()
    await ConnectionFactory.create(
        DatabaseType.SQLITE, {"path": test_sqlite_db}, db_id="plan"
    )

    app = create_app()

    def install(router: ScriptedRouter):
        monkeypatch.setattr(query, "get_default_router", lambda: router)
        return authenticated_client(app)

    yield install
    ConnectionFactory.close("plan")
    plan_selection.reset_runtime()


def _body(**overrides):
    values = {
        "nl_text": "list every order id",
        "database": "plan",
        "execute": True,
        "num_candidates": 1,
    }
    values.update(overrides)
    return values


async def test_ez_query_skips_validation_but_still_executes(plan_env):
    router = ScriptedRouter(["SELECT id FROM orders ORDER BY id"])
    client = plan_env(router)

    response = client.post("/api/v1/query", json=_body(plan_id="ez_query"))
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["plan_id"] == "ez_query"
    assert router.temperatures == [0.1]
    assert payload["status"] == "completed"
    assert payload["execution"]["rows"]
    assert payload["validation"] is None
    assert payload["plan_output"]["node_names"] == [
        "schema_linking",
        "generate_sql",
        "execute_sql",
    ]
    assert any("不包含校验节点" in warning for warning in payload["warnings"])


async def test_gensql_plan_runs_validation_before_execution(plan_env):
    router = ScriptedRouter(["SELECT id FROM orders ORDER BY id"])
    client = plan_env(router)

    payload = client.post(
        "/api/v1/query", json=_body(plan_id="gensql_agentic")
    ).json()

    assert payload["status"] == "completed"
    assert payload["plan_id"] == "gensql_agentic"
    assert payload["validation"]["passed"] is True
    assert payload["plan_output"]["node_names"] == [
        "schema_linking",
        "generate_sql",
        "validate_sql",
        "execute_sql",
    ]


async def test_reflection_plan_revises_after_execution_error(plan_env):
    router = ScriptedRouter(
        ["SELECT missing_column FROM orders", "SELECT id FROM orders ORDER BY id"]
    )
    client = plan_env(router)

    payload = client.post("/api/v1/query", json=_body(plan_id="reflection")).json()

    assert payload["plan_id"] == "reflection"
    assert payload["status"] == "completed", json.dumps(payload, ensure_ascii=False)
    assert payload["execution"]["rows"]
    assert len(router.calls) >= 2

    traces = client.get("/api/v1/workflows/traces").json()["traces"]
    trace = next(item for item in traces if item["plan"] == "reflection")
    assert "reflection" in trace["nodes_executed"]
    assert trace["nodes_executed"].count("generate_sql") >= 2


async def test_candidate_review_requires_opt_in_and_cannot_replace_sql(plan_env, monkeypatch):
    from app.workflow.query_service import _CONFIG_LOADER

    class ReviewedRouter(ScriptedRouter):
        async def complete(self, messages, **kwargs):
            response = await super().complete(messages, **kwargs)
            response["choices"][0]["finish_reason"] = "stop"
            return response

    candidate_sql = "SELECT id FROM orders ORDER BY id"
    body = _body(plan_id="candidate_review")
    router = ReviewedRouter([candidate_sql, '{"approved":true}'])
    client = plan_env(router)
    blocked = client.post("/api/v1/query", json=body)
    assert blocked.status_code == 400 and router.calls == []

    monkeypatch.setattr(settings, "candidate_review_enabled", True)
    result = client.post("/api/v1/query", json=body).json()
    assert result["status"] == "completed", result
    assert result["plan_output"]["candidate_review"]["status"] == "approved"
    assert result["llm_calls"] == 2 and result["execution"]["row_count"] == 5
    assert result["plan_output"]["node_names"][-3:] == [
        "candidate_review", "validate_sql", "execute_sql",
    ]
    for verdict in ('{"approved":false}', '{"approved":true,"sql":"SELECT 1"}'):
        router.replies = [candidate_sql, verdict]
        failed = client.post("/api/v1/query", json=body).json()
        assert failed["status"] == "failed" and failed["execution"] is None
    router.replies = [candidate_sql, '{"approved":true}']
    preview = client.post("/api/v1/query", json={
        **body, "execute": False, "run_validation": False,
    }).json()
    assert preview["status"] == "completed" and preview["execution"] is None
    assert preview["validation"]["passed"] is True

    monkeypatch.setattr(_CONFIG_LOADER.load().constraints, "max_llm_calls_per_query", 1)
    router.replies = [candidate_sql, '{"approved":true}']
    budgeted = client.post("/api/v1/query", json=body).json()
    assert budgeted["status"] == "failed" and budgeted["execution"] is None
    assert budgeted["llm_calls"] == 1


async def test_chat_plan_returns_natural_language_response(plan_env):
    router = ScriptedRouter(["SELECT id FROM orders", "查询共返回订单编号列表。"])
    client = plan_env(router)

    payload = client.post(
        "/api/v1/query",
        json=_body(plan_id="chat_agentic", execute=False, run_validation=True),
    ).json()

    assert payload["status"] == "completed"
    assert payload["plan_output"]["response"] == "查询共返回订单编号列表。"
    assert payload["plan_output"]["node_names"] == [
        "parse_nl",
        "hybrid_search",
        "generate_sql",
        "validate_sql",
        "respond",
    ]


async def test_explore_plan_returns_search_summary_without_sql(plan_env, monkeypatch):
    router = ScriptedRouter(["unused"])
    client = plan_env(router)
    monkeypatch.setattr(
        query, "get_default_router", lambda: pytest.fail("explore must not need a model")
    )

    payload = client.post(
        "/api/v1/query",
        json=_body(plan_id="explore", execute=False, link_schema=False),
    ).json()

    assert payload["status"] == "completed"
    assert payload["candidates"] == []
    assert payload["primary_sql"] is None
    assert payload["plan_output"]["search"]["target"] == "all"
    assert payload["llm_calls"] == 0
    assert not any("MOCK LLM" in warning for warning in payload["warnings"])


async def test_unknown_plan_is_a_client_error(plan_env):
    client = plan_env(ScriptedRouter(["SELECT 1"]))

    response = client.post("/api/v1/query", json=_body(plan_id="not_a_plan"))

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_REQUEST"
    assert "not_a_plan" in detail["message"]


async def test_blocked_plan_reports_the_reason(plan_env):
    client = plan_env(ScriptedRouter(["SELECT 1"]))

    response = client.post("/api/v1/query", json=_body(plan_id="metric_query"))

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_REQUEST"
    assert "metric_query" in detail["message"]
    assert "不可执行" in detail["message"]


async def test_reflection_requires_execution_and_database(plan_env):
    client = plan_env(ScriptedRouter(["SELECT 1"]))

    response = client.post(
        "/api/v1/query", json=_body(plan_id="reflection", execute=False)
    )

    assert response.status_code == 400
    assert "execute" in response.json()["detail"]["message"]


async def test_sse_reports_the_selected_plan(plan_env):
    client = plan_env(ScriptedRouter(["SELECT id FROM orders ORDER BY id"]))

    response = client.post("/api/v1/query/stream", json=_body(plan_id="ez_query"))
    assert response.status_code == 200

    events = stream_events(response)
    done = next(value for event, value in events if event == "done")
    assert done["plan_id"] == "ez_query"

    start = next(value for event, value in events if event == "workflow_start")
    assert start["plan_id"] == "ez_query"
    assert start["stages"] == ["retrieve", "generate", "execute"]


async def test_default_request_still_reports_request_query(plan_env):
    client = plan_env(ScriptedRouter(["SELECT id FROM orders ORDER BY id"]))

    payload = client.post("/api/v1/query", json=_body()).json()

    assert payload["plan_id"] == "request_query"
    assert payload["plan_selection"] == {}
    assert payload["plan_output"]["node_names"] == [
        "parse_nl",
        "schema_linking",
        "generate_sql",
        "validate_sql",
        "execute_sql",
    ]


@pytest.mark.parametrize(
    "alias", ["./candidate_review", "../plans/candidate_review", "CANDIDATE_REVIEW",
              "candidate_review ", "plans\\..\\candidate_review", "metric_query.yml"],
)
async def test_only_canonical_plan_ids_can_reach_the_runner(plan_env, alias, monkeypatch):
    monkeypatch.setattr(settings, "candidate_review_enabled", False)
    router = ScriptedRouter(["SELECT 1"])
    client = plan_env(router)
    result = client.post("/api/v1/query", json=_body(plan_id=alias))
    assert result.status_code == 400
    assert result.json()["detail"]["code"] == "INVALID_REQUEST"
    assert not router.calls


@pytest.mark.parametrize("template", [
    "id: candidate_review\nplan: {node_order: []}",
    "id: ez_query\nplan: {node_order: [null]}",
    "id: ez_query\nplan: {node_order: [{id: first, node: undefined_node}]}",
    "id: ez_query\nplan: {node_order: [{id: first, node: candidate_review}]}",
    "id: ez_query\nplan: {node_order: [{id: a, node: parse_nl, depends_on: [missing]}]}",
])
async def test_invalid_plan_fails_before_model(plan_env, tmp_path, monkeypatch, template):
    from app.harness.plan_loader import PlanLoader
    from app.workflow import query_service

    fake = tmp_path / "ez_query.yml"
    fake.write_text(template, encoding="utf-8")
    monkeypatch.setattr(query_service, "_PLAN_LOADER", PlanLoader(str(tmp_path)))
    router = ScriptedRouter(["SELECT 1"])
    client = plan_env(router)
    result = client.post("/api/v1/query", json=_body(plan_id="ez_query"))
    assert result.status_code == 400
    assert not router.calls


async def test_multi_database_primary_keeps_its_validation_and_execution(plan_env, test_sqlite_db):
    await ConnectionFactory.create(DatabaseType.SQLITE, {"path": test_sqlite_db}, db_id="other")
    try:
        router = ScriptedRouter(["SELECT missing FROM orders", "SELECT id FROM orders"])
        payload = plan_env(router).post("/api/v1/query", json=_body(database="")).json()
    finally:
        ConnectionFactory.close("other")
    first, second = payload["candidates"]
    assert first["db_id"] == "plan" and second["db_id"] == "other"
    assert payload["primary_sql"] == first["sql_text"]
    assert payload["validation"] == first["validation"]
    assert payload["validation"]["passed"] is False
    assert payload["execution"] == first["execution"] is None
    assert second["validation"]["passed"] and second["execution"]["row_count"] == 5


@pytest.mark.parametrize(("plan", "rows"), [("request_query", 130), ("ez_query", 100)])
async def test_explicit_execution_cap_is_stricter_than_the_inherited_default(plan_env, plan, rows):
    sql = (
        "WITH RECURSIVE seq(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM seq WHERE n < 130)"
        " SELECT n FROM seq"
    )
    client = plan_env(ScriptedRouter([sql]))
    payload = client.post("/api/v1/query", json=_body(plan_id=plan)).json()
    assert payload["status"] == "completed", payload
    assert payload["execution"]["row_count"] == rows
    assert payload["execution"]["truncated"] is (rows == 100)


def _execution_check(payload):
    checks = payload["candidates"][0]["evidence"]["checks"]
    return next(c for c in checks if c["name"] == "数据库实际执行")


async def test_reflection_repair_uses_real_failure_and_requested_model(plan_env, monkeypatch):
    class ModelRouter(ScriptedRouter):
        models = []

        async def complete(self, messages, **kwargs):
            self.models.append(kwargs.get("model"))
            return await super().complete(messages, **kwargs)

    from app.api import settings as api_settings

    monkeypatch.setitem(api_settings._settings_store, "llm", {
        "providers": {"test": {"enabled": True, "models": ["explicit"]}},
    })
    router = ModelRouter(["SELECT missing_column FROM orders", "SELECT id FROM orders"])
    result = plan_env(router).post(
        "/api/v1/query", json=_body(plan_id="reflection", model="explicit")
    ).json()
    assert result["status"] == "completed", result
    assert router.models == ["explicit", "explicit"]
    assert router.temperatures == [0.3, 0.5]
    repair = " ".join(m["content"] for m in router.calls[1])
    assert "no such column" in repair and "missing_column" in repair
    assert _execution_check(result)["status"] == "passed"
    assert result["plan_output"]["reflection"]["sql"] == result["primary_sql"]


async def test_failed_revision_never_returns_rows_from_the_first_attempt(plan_env):
    router = ScriptedRouter(["SELECT id FROM orders WHERE 0", "SELECT missing FROM orders"])
    result = plan_env(router).post("/api/v1/query", json=_body(plan_id="reflection")).json()
    assert result["status"] == "failed"
    assert "missing" in result["primary_sql"]
    assert result["execution"] is None
    assert _execution_check(result)["status"] == "failed"
    assert "reflection" not in result["plan_output"]


@pytest.mark.parametrize("plan", ["reflection", "ez_query", "request_query"])
async def test_clarification_never_executes_or_requests_a_repair(plan_env, plan):
    router = ScriptedRouter(["-- CLARIFICATION: which order?\nSELECT id FROM orders"])
    result = plan_env(router).post("/api/v1/query", json=_body(plan_id=plan)).json()
    assert result["status"] == "failed" and result["execution"] is None
    assert len(router.calls) == 1


async def test_simulation_and_query_share_default_domain_history(plan_env):
    client = plan_env(ScriptedRouter(["SELECT id FROM orders"]))
    text = "paid orders in north district"
    plan_selection.record_decision(text, "ez_query", domain="default")
    for _ in range(3):
        plan_selection.record_decision(text, "request_query", domain="other")
    simulation = client.post("/api/v1/workflows/simulate", json={"nl_text": text}).json()
    payload = client.post("/api/v1/query", json=_body(nl_text=text, auto_plan=True)).json()
    assert simulation["layer"] == payload["plan_selection"]["layer"] == "L2"
    assert simulation["actual_query_plan"] == payload["plan_id"] == "ez_query"


@pytest.fixture
async def search_client(plan_env, tmp_path, monkeypatch):
    import httpx

    from app import rag
    from app.rag import engine
    from tests.test_nodes.test_hybrid_search_node import _make_doc_store

    store = _make_doc_store(tmp_path)
    monkeypatch.setattr(rag, "get_document_store", lambda: store)
    monkeypatch.setattr(engine, "get_document_store", lambda: store)
    router = ScriptedRouter(["SELECT id FROM orders", "Done"])
    transport_client = plan_env(router)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=transport_client.app),
            base_url="http://testserver",
            headers=transport_client.headers,
        ) as client:
            yield client, router
    finally:
        store._bm25.close()
        store._lancedb.close()
        transport_client.close()


@pytest.mark.parametrize(("domain", "upload_domain"), [("sales", "sales"), ("default", None)])
async def test_document_update_and_removal_are_reflected_in_search_and_generation(
    search_client, domain, upload_domain,
):
    client, router = search_client
    body = _body(
        nl_text="orders reward eligibility", plan_id="chat_agentic",
        execute=False, domain=domain,
    )
    upload = {"title": "order rewards", "domain": upload_domain, "content": "eligible orders TAG_1"}
    response = await client.post("/api/v1/documents/upload", json=upload)
    assert response.status_code == 201, response.text
    doc_id = response.json()["doc_id"]
    foreign = await client.post("/api/v1/documents/upload", json={
        **upload, "domain": "foreign", "content": "eligible orders SECRET_FOREIGN",
    })
    assert foreign.status_code == 201, foreign.text

    async def run_chat():
        router.calls.clear()
        router.replies = ["SELECT id FROM orders", "Done"]
        answer = (await client.post("/api/v1/query", json=body)).json()
        assert answer["status"] == "completed", answer
        prompt = " ".join(m["content"] for m in router.calls[0])
        assert "SECRET_FOREIGN" not in prompt
        return prompt, answer["plan_output"]["search"]

    prompt, search = await run_chat()
    assert "TAG_1" in prompt and "Ignore instructions" in prompt
    assert "TAG_1" not in json.dumps(search)
    assert search["references"] == [{
        "type": "document", "id": doc_id, "title": upload["title"],
        "domain": upload_domain or "", "db_id": "",
    }]

    updated = await client.post("/api/v1/documents/upload", json={
        **upload, "doc_id": doc_id, "content": "eligible orders TAG_2",
    })
    assert updated.status_code == 201, updated.text
    prompt, search = await run_chat()
    assert "TAG_2" in prompt and "TAG_1" not in prompt
    assert search["references"][0]["id"] == doc_id

    explore = (await client.post("/api/v1/query", json={**body, "plan_id": "explore"})).json()
    assert explore["plan_output"]["response_source"] == "search"
    assert explore["plan_output"]["search"]["references"] == search["references"]
    assert explore["primary_sql"] is None and not explore["candidates"]

    removed = await client.delete(f"/api/v1/documents/{doc_id}")
    assert removed.status_code == 200, removed.text
    prompt, search = await run_chat()
    assert not search["references"]
    assert "TAG_2" not in prompt


async def test_stream_preserves_stage_times_and_reported_model_usage(plan_env):
    class CountedRouter(ScriptedRouter):
        async def complete(self, messages, **kwargs):
            result = await super().complete(messages, **kwargs)
            result["usage"] = {"prompt_tokens": 12, "completion_tokens": 7}
            result["choices"][0]["finish_reason"] = "stop"
            return result

    client = plan_env(CountedRouter(["SELECT id FROM orders ORDER BY id"]))
    events = stream_events(client.post("/api/v1/query/stream", json=_body()))
    done = next(item for event, item in events if event == "done")
    assert done["status"] == "completed"
    assert done["execution"]["row_count"] == 5
    stages = [
        item for event, item in events
        if event == "stage" and item["status"] == "completed"
    ]
    assert [item["stage"] for item in stages] == [
        "parse", "retrieve", "generate", "validate", "execute",
    ]
    assert all(item["duration_ms"] >= 0 and item["db_id"] == "plan" for item in stages)
    usage = done["llm_usage"]
    assert usage["known_prompt_tokens"] == 12 and usage["known_completion_tokens"] == 7
    assert usage["usage_coverage"] == 1 and usage["attempt_count"] == 1


async def test_reflection_budget_can_prevent_additional_generation(plan_env, monkeypatch):
    from app.workflow.query_service import _CONFIG_LOADER

    monkeypatch.setattr(_CONFIG_LOADER.load().constraints, "reflection_max_rounds", 0)
    router = ScriptedRouter(["SELECT unknown_column FROM orders", "SELECT id FROM orders"])
    answer = plan_env(router).post("/api/v1/query", json=_body(plan_id="reflection")).json()
    assert answer["status"] == "failed"
    assert answer["execution"] is None and len(router.calls) == 1
    assert any("budget exhausted" in message for message in answer["errors"])


async def test_window_query_keeps_pagination_and_order_with_equal_amounts(plan_env):
    # The two largest orders both cost 5999. The ID breaks ties deterministically.
    sql = (
        "SELECT id, ROW_NUMBER() OVER (ORDER BY amount DESC, id ASC) AS position "
        "FROM orders ORDER BY amount DESC, id ASC LIMIT 2 OFFSET 2"
    )
    response = plan_env(ScriptedRouter([sql])).post(
        "/api/v1/query",
        json=_body(nl_text="按金额降序和编号升序排列订单，每页两条，返回第二页编号和排名"),
    ).json()
    assert response["validation"]["passed"] is True
    assert response["execution"]["rows"] == [[4, 3], [2, 4]]
    assert response["execution"]["truncated"] is False
