"""Regression tests for continuous-learning API response types."""

from __future__ import annotations

import importlib

import pytest

from app.api import learning


@pytest.mark.asyncio
async def test_learning_stats_normalizes_string_average_rating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The workspace must always receive a number it can format with toFixed."""
    monkeypatch.setattr(learning, "_sync_with_feedback_store", lambda: None)
    monkeypatch.setattr(learning, "_get_fresh_candidates", lambda: [])
    monkeypatch.setitem(learning._learning_store, "total_queries", 1)
    monkeypatch.setitem(learning._learning_store, "total_feedback", 2)
    monkeypatch.setitem(learning._learning_store, "avg_rating", "3.00")

    stats = await learning.learning_stats()

    assert stats["avg_rating"] == 3.0
    assert isinstance(stats["avg_rating"], float)


async def test_cold_start_preserves_live_review_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.storage import mysql_store

    class Snapshot:
        async def get_learning_stats(self):
            return {
                "total_queries": 10, "total_feedback": 4, "avg_rating": "3.25",
                "rule_candidates_count": 9, "pending_review_count": 0, "approved_rules_count": 9,
            }

    monkeypatch.setattr(learning, "_sync_with_feedback_store", lambda: None)
    monkeypatch.setattr(learning, "_get_fresh_candidates", lambda: [{"status": "pending_review"}])
    monkeypatch.setitem(learning._learning_store, "total_queries", 0)
    monkeypatch.setattr(mysql_store, "get_store", Snapshot)
    stats = await learning.learning_stats()
    assert (stats["total_queries"], stats["total_feedback"], stats["avg_rating"]) == (10, 4, 3.25)
    assert stats["rule_candidates_count"] == stats["pending_review_count"] == 1
    assert stats["approved_rules_count"] == 0


@pytest.mark.parametrize("warm", [False, True])
async def test_trends_count_only_rated_samples_in_window(monkeypatch, tmp_path, warm):
    from datetime import date, timedelta

    from app.storage import mysql_store

    module = importlib.import_module("app.learning.feedback_collector")
    store = module.FeedbackCollector(str(tmp_path / "ratings.db"))
    today = date.today()
    yesterday = today - timedelta(days=1)
    memory = [{"date": yesterday.isoformat(), "query_count": 99}]
    if warm:
        memory.append({"date": today.isoformat(), "query_count": 3})
    monkeypatch.setitem(learning._learning_store, "quality_trends", memory)
    monkeypatch.setattr(module, "feedback_collector", store)
    monkeypatch.setattr(mysql_store, "get_store", lambda: None)
    try:
        store.collect("s", "q", "question", "SELECT 1", rating=4)
        store.collect("s", "q", "question", "SELECT 1", rating=2)
        store.collect("auto", "q", "question", "SELECT 1", rating=0)
        store.close()
        data = await learning.quality_trends(days=1)
        assert [r["date"] for r in data["trends"]] == [today.isoformat()]
        assert data["summary"] == {
            "current_accuracy": 0.6, "total_queries": 3 if warm else 0, "total_feedback": 2,
        }
        assert "feedback_count" not in memory[-1]
    finally:
        store.close()


async def test_trends_do_not_lose_ratings_behind_recent_unrated_queries(monkeypatch, tmp_path):
    from app.storage import mysql_store

    module = importlib.import_module("app.learning.feedback_collector")
    store = module.FeedbackCollector(str(tmp_path / "ratings.db"))
    monkeypatch.setitem(learning._learning_store, "quality_trends", [])
    monkeypatch.setattr(module, "feedback_collector", store)
    monkeypatch.setattr(mysql_store, "get_store", lambda: None)
    try:
        store.collect("s", "first", "question", "SELECT 1", rating=5)
        db = store._get_conn()
        db.executemany(
            "INSERT INTO feedback_records "
            "(id, session_id, query_id, nl_input, sql_generated, rating, created_at) "
            "VALUES (?, 'auto', 'q', '', '', 0, strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
            ((str(i),) for i in range(501)),
        )
        db.commit()
        data = await learning.quality_trends()
        assert data["summary"]["total_feedback"] == 1
        assert data["summary"]["current_accuracy"] == 1.0
    finally:
        store.close()


@pytest.mark.parametrize("days", [0, -1, 10**20])
async def test_quality_rejects_invalid_calendar_window(days):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as caught:
        await learning.quality_trends(days=days)
    assert caught.value.status_code == 422


async def test_quality_failure_never_claims_empty_history(monkeypatch):
    from fastapi import HTTPException

    module = importlib.import_module("app.learning.feedback_collector")
    monkeypatch.setitem(learning._learning_store, "quality_trends", [{"date": "2020-01-01"}])

    def unavailable(*_):
        raise OSError("private path")

    monkeypatch.setattr(module.feedback_collector, "daily_ratings", unavailable)
    with pytest.raises(HTTPException) as caught:
        await learning.quality_trends()
    assert caught.value.status_code == 503
    assert "private" not in caught.value.detail
