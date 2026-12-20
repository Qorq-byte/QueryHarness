"""The L2 history lookup keeps ordering and tenant isolation off the event loop."""

import asyncio
import threading

from app.auth.tenant import get_current_tenant_id, tenant_scope
from app.harness.plan_loader import PlanLoader
from app.workflow.history_store import PlanHistoryStore
from app.workflow.plan_selector import PlanSelector


def test_exact_then_similar_then_most_recent_order(tmp_path):
    store = PlanHistoryStore(tmp_path / "history.db")
    query = "paid orders in region north"
    try:
        for i in range(600):
            store.record(f"paid orders in region {i}", f"plan-{i}", domain="store")
        store.record(query.upper() + "!", "exact", domain="store")
        store.record(query, "other", domain="elsewhere")
        with tenant_scope(8):
            store.record(query, "foreign", domain="store")
        matches = store.find_similar(query, domain="store", limit=5)
        assert [m.plan_id for m in matches] == [
            "exact", "plan-599", "plan-598", "plan-597", "plan-596",
        ]
        assert [m.similarity for m in matches] == [1.0, 0.6, 0.6, 0.6, 0.6]
        assert len(store.find_similar(query, domain="store", limit=605)) == 601
    finally:
        store.close()


async def test_history_lookup_runs_off_loop_in_the_same_tenant(tmp_path, monkeypatch):
    store = PlanHistoryStore(tmp_path / "history.db")
    selector = PlanSelector(plan_loader=PlanLoader(), history_store=store)
    caller_thread = threading.get_ident()
    original = store.find_similar
    seen = []

    def lookup(*args, **kwargs):
        seen.append((threading.get_ident(), get_current_tenant_id()))
        return original(*args, **kwargs)

    monkeypatch.setattr(store, "find_similar", lookup)
    question = "paid orders in region north"
    try:
        with tenant_scope(8):
            store.record(question, "ez_query", domain="store")
            result = await selector.select(question, domain="store")
        assert result.plan_id == "ez_query" and result.layer == "L2"
        assert len(seen) == 1 and seen[0][0] != caller_thread and seen[0][1] == 8
        assert store.count() == 0
    finally:
        store.close()


async def test_concurrent_history_access_preserves_each_tenant(tmp_path):
    store = PlanHistoryStore(tmp_path / "history.db")

    async def record(tenant, i):
        with tenant_scope(tenant):
            await asyncio.to_thread(store.record, f"orders {i}", f"plan-{tenant}")
            matches = await asyncio.to_thread(store.find_similar, f"orders {i}")
            assert matches[0].plan_id == f"plan-{tenant}"

    try:
        await asyncio.gather(*(record(tenant, i) for i in range(20) for tenant in (1, 2)))
        for tenant in (1, 2):
            with tenant_scope(tenant):
                assert store.count() == 20
    finally:
        store.close()
