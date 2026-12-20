"""Approved rules reach generation prompts, validation and the response."""

from __future__ import annotations

import pytest

from app.api import create_app, query
from app.db.connections import ConnectionFactory, DatabaseType
from app.learning.rule_registry import configure_learned_rules
from app.llm.router import LiteLLMRouter, RouterConfig
from tests.api_client import authenticated_client


class CaptureRouter(LiteLLMRouter):
    def __init__(self, reply: str = "SELECT id FROM orders") -> None:
        super().__init__(RouterConfig(), mock_mode=True)
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages, **kwargs):
        self.calls.append(messages)
        return {"choices": [{"message": {"content": self.reply}}]}

    @property
    def prompt_text(self) -> str:
        return "\n".join(
            message.get("content", "")
            for message in (self.calls[0] if self.calls else [])
        )


@pytest.fixture
async def rules_env(test_sqlite_db, monkeypatch, tmp_path):
    monkeypatch.setattr(ConnectionFactory, "_connections", {})
    monkeypatch.setattr(ConnectionFactory, "_infos", {})
    registry = configure_learned_rules(tmp_path / "learned_rules.db")
    await ConnectionFactory.create(
        DatabaseType.SQLITE, {"path": test_sqlite_db}, db_id="rules"
    )
    router = CaptureRouter()
    monkeypatch.setattr(query, "get_default_router", lambda: router)
    client = authenticated_client(create_app())
    yield client, registry, router
    ConnectionFactory.close("rules")
    configure_learned_rules(None)


def _approve(registry, rule_id="cr_rules", **payload):
    values = {
        "description": "订单查询必须带条件",
        "pattern": "订单",
        "suggested_enforcement": {"require_where": "true"},
        "domain": "",
        "confidence": 0.9,
        "source_count": 4,
    }
    values.update(payload)
    registry.record_review(rule_id, "approved", values)


def _body(**overrides):
    values = {
        "nl_text": "列出订单",
        "database": "rules",
        "execute": False,
        "run_validation": True,
        "num_candidates": 1,
    }
    values.update(overrides)
    return values


async def test_approved_rule_enters_prompt_and_validation(rules_env):
    client, registry, router = rules_env
    _approve(registry)

    payload = client.post("/api/v1/query", json=_body()).json()

    assert payload["applied_rules"] == [
        {
            "id": "cr_rules",
            "description": "订单查询必须带条件",
            "pattern": "订单",
            "source": "learned",
        }
    ]
    assert "订单查询必须带条件" in router.prompt_text
    validation = payload["validation"]
    reported = validation["business_warnings"] + validation["warnings"]
    assert any("RULE_WARNING" in warning for warning in reported)


async def test_non_matching_rule_is_not_applied(rules_env):
    client, registry, router = rules_env
    _approve(registry, pattern="退款")

    payload = client.post("/api/v1/query", json=_body()).json()

    assert payload["applied_rules"] == []
    assert "订单查询必须带条件" not in router.prompt_text


async def test_rejected_rule_is_not_applied(rules_env):
    client, registry, router = rules_env
    _approve(registry)
    registry.record_review("cr_rules", "rejected", {"description": "订单查询必须带条件"})

    payload = client.post("/api/v1/query", json=_body()).json()

    assert payload["applied_rules"] == []
    assert "订单查询必须带条件" not in router.prompt_text


async def test_domain_scoped_rule_only_applies_to_its_domain(rules_env):
    client, registry, _router = rules_env
    _approve(registry, domain="finance")

    payload = client.post("/api/v1/query", json=_body(domain="default")).json()

    assert payload["applied_rules"] == []


async def test_unreadable_store_degrades_with_a_warning(rules_env, tmp_path):
    client, _registry, _router = rules_env
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory", encoding="utf-8")
    configure_learned_rules(blocked / "rules.db")

    payload = client.post("/api/v1/query", json=_body()).json()

    assert payload["status"] in {"completed", "failed"}
    assert payload["applied_rules"] == []
    assert any("学习规则存储不可读" in warning for warning in payload["warnings"])


async def test_review_endpoint_persists_to_the_learned_store(rules_env):
    client, registry, _router = rules_env
    from app.api import learning as learning_api

    learning_api._learning_store["rule_candidates"].append(
        {
            "id": "cr_api",
            "description": "按地区聚合需要 GROUP BY",
            "pattern": "地区",
            "sql_template": "地区",
            "confidence": 0.7,
            "source_count": 2,
            "status": "pending_review",
            "domain_id": "",
            "suggested_enforcement": {"require_where": "true"},
        }
    )

    response = client.post(
        "/api/v1/learning/rule-candidates/review",
        params={"rule_id": "cr_api", "action": "approve"},
    )

    assert response.status_code == 200
    stored = registry.store.get("cr_api")
    assert stored is not None
    assert stored.status == "approved"
    assert stored.pattern == "地区"
    assert stored.enforce == ["require_where=true"]

    # Cleanup so later tests do not see this candidate.
    learning_api._learning_store["rule_candidates"] = [
        item
        for item in learning_api._learning_store["rule_candidates"]
        if item.get("id") != "cr_api"
    ]


async def test_rule_store_is_optional_for_review(rules_env, tmp_path):
    client, _registry, _router = rules_env
    from app.api import learning as learning_api

    learning_api._learning_store["rule_candidates"].append(
        {
            "id": "cr_nostore",
            "description": "x",
            "pattern": "x",
            "sql_template": "x",
            "confidence": 0.1,
            "source_count": 1,
            "status": "pending_review",
            "domain_id": "",
        }
    )
    blocked = tmp_path / "blocked_store"
    blocked.write_text("not a directory", encoding="utf-8")
    configure_learned_rules(blocked / "rules.db")

    response = client.post(
        "/api/v1/learning/rule-candidates/review",
        params={"rule_id": "cr_nostore", "action": "approve"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "error"
    assert response.json()["persisted"] is False
    assert learning_api._learning_store["rule_candidates"][-1]["status"] == "pending_review"
    learning_api._learning_store["rule_candidates"] = [
        item
        for item in learning_api._learning_store["rule_candidates"]
        if item.get("id") != "cr_nostore"
    ]


@pytest.fixture
def learning_queue(monkeypatch, tmp_path):
    from importlib import import_module

    from app.api import feedback, learning
    from app.learning.feedback_collector import FeedbackCollector
    from app.learning.query_pair_store import QueryPairStore

    collector = FeedbackCollector(str(tmp_path / "feedback.db"))
    pairs = QueryPairStore(str(tmp_path / "pairs.db"))
    monkeypatch.setattr(
        import_module("app.learning.feedback_collector"), "feedback_collector", collector
    )
    monkeypatch.setattr(import_module("app.learning.query_pair_store"), "query_pair_store", pairs)
    monkeypatch.setattr(feedback, "_feedback_store", [])
    monkeypatch.setattr(feedback, "get_store", lambda: None)
    monkeypatch.setattr(learning, "get_store", lambda: None)
    monkeypatch.setattr("app.storage.mysql_store.get_store", lambda: None)
    monkeypatch.setitem(learning._learning_store, "rule_candidates", [])
    yield collector, pairs
    learning.close_learning_stores()


def _sample(number, **overrides):
    return {
        "query_id": f"query-{number}", "session_id": "orders", "domain": "sales",
        "nl_input": "Orders (paid)?", "sql_generated": "SELECT id FROM orders",
        "sql_final": "SELECT id FROM orders WHERE status = 'paid'", "rating": 4, **overrides,
    }


async def test_real_feedback_approval_survives_reopen_and_stays_advisory(
    rules_env, learning_queue, tmp_path,
):
    from app.api.learning import close_learning_stores

    client, _, router = rules_env
    collector, pairs = learning_queue
    path = "/api/v1/learning/rule-candidates"
    for i, sample in enumerate((
        _sample(1), _sample(2, domain="other"), _sample(3, nl_input="Other orders"),
        _sample(4, sql_final="SELECT id FROM orders WHERE status = 'unpaid'"),
    )):
        result = client.post("/api/v1/feedback", json=sample).json()
        assert result["learning"] is True, i
    assert client.get(path).json()["total"] == 0
    client.post("/api/v1/feedback", json=_sample(5, nl_input="orders   (PAID)?"))

    [candidate] = client.get(path).json()["candidates"]
    assert candidate["domain"] == "sales" and candidate["source_count"] == 2
    assert candidate["suggested_enforcement"]["require_where"] == "true"
    assert set(candidate["supporting_query_ids"]) == {"query-1", "query-5"}
    rule_id = candidate["id"]
    assert rule_id == "cr_73ddb5d1453e9d65e957e9cb"  # Existing approval IDs stay usable.
    decision = client.post(path + "/review", params={"rule_id": rule_id}).json()
    assert decision["status"] == "ok" and decision["persisted"] is True
    close_learning_stores()
    assert collector._conn is None and pairs._conn is None
    configure_learned_rules(tmp_path / "learned_rules.db")
    assert client.get(path).json()["total"] == 0
    [approved] = client.get(path, params={"status": "approved"}).json()["candidates"]
    assert approved["id"] == rule_id and approved["status"] == "approved"

    question = _body(nl_text="Orders (paid)?", domain="sales", execute=True)
    answer = client.post("/api/v1/query", json=question).json()
    assert [r["id"] for r in answer["applied_rules"]] == [rule_id]
    assert rule_id in router.prompt_text
    assert answer["validation"]["passed"] is True
    assert any("RULE_WARNING" in w for w in answer["validation"]["business_warnings"])
    assert answer["primary_sql"] == "SELECT id FROM orders"
    assert answer["execution"]["row_count"] == 5
    for change in ({"domain": "other"}, {"domain": ""}, {"nl_text": "Orders paid"}):
        answer = client.post("/api/v1/query", json={**question, **change}).json()
        assert answer["applied_rules"] == []


@pytest.mark.parametrize("use_wrapper", [True, False])
async def test_agent_sample_and_rest_sample_share_a_scoped_rejection(
    rules_env, learning_queue, tmp_path, use_wrapper,
):
    from app.agents.feedback import FeedbackAgent
    from app.api.learning import close_learning_stores

    client, _, _router = rules_env
    path = "/api/v1/learning/rule-candidates"
    sample = _sample(1)
    feedback = {
        "turn_id": sample["query_id"], "session_id": sample["session_id"], "rating": 4,
        "original_sql": sample["sql_generated"], "final_sql": sample["sql_final"],
    }
    if use_wrapper:
        result = await FeedbackAgent().record_feedback(
            domain_id=sample["domain"], nl_input=sample["nl_input"], **feedback,
        )
    else:
        from app.models.domain import DomainConfig

        result = await FeedbackAgent().execute(
            {**feedback, "query_text": sample["nl_input"]},
            {"domain": DomainConfig(name=sample["domain"])},
        )
    assert result.metadata["learning_pipeline"] is True
    client.post("/api/v1/feedback", json=_sample(2))
    [rule] = client.get(path).json()["candidates"]
    assert rule["domain"] == "sales" and rule["source_count"] == 2
    decision = client.post(path + "/review", params={
        "rule_id": rule["id"], "action": "reject",
    }).json()
    assert decision["persisted"] is True
    close_learning_stores()
    configure_learned_rules(tmp_path / "learned_rules.db")
    assert client.get(path).json()["total"] == 0
    assert client.get(path, params={"status": "rejected"}).json()["total"] == 1
    client.post("/api/v1/feedback", json=_sample(3))
    [pending] = client.get(path).json()["candidates"]
    assert pending["id"] == rule["id"] and pending["source_count"] == 3


async def test_reformatting_only_adds_the_real_predicate(rules_env, learning_queue):
    client, _, _ = rules_env
    original = (
        "-- 订单\nSELECT name AS table_name\nFROM sqlite_master\n"
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'\nORDER BY name;"
    )
    edited = (
        "SELECT name AS table_name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' AND name <> 'users' ORDER BY name;"
    )
    for n, final in enumerate((edited, edited.replace("name <> 'users'", "name<>'users'"))):
        sample = _sample(n, nl_input="列出业务表", sql_generated=original, sql_final=final)
        response = client.post("/api/v1/feedback", json=sample)
        assert response.json()["learning"] is True
    queue = client.get("/api/v1/learning/rule-candidates").json()
    assert queue["total"] == 1
    [candidate] = queue["candidates"]
    assert candidate["source_count"] == 2
    assert candidate["sql_template"] == "AND name <> 'users'"
    assert candidate["suggested_enforcement"] == {"require_where": "true", "require": "name"}
