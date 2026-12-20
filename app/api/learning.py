"""Learning & continuous improvement API endpoints.

See SPEC 6.6 (Learning & Feedback API) for the full specification.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.storage.mysql_store import get_store

logger = logging.getLogger(__name__)

router = APIRouter()

# ── In-memory learning store ────────────────────────────────────────────

_learning_store: dict[str, Any] = {
    "total_queries": 0,
    "total_feedback": 0,
    "avg_rating": 0.0,
    "query_pairs": [],
    "rule_candidates": [],
    "quality_trends": [],
}


async def aclose_learning_embeddings() -> None:
    """Stop the query-pair store's independent embedding client."""
    from app.learning.query_pair_store import query_pair_store

    await query_pair_store.aclose_embeddings()


def close_learning_stores() -> None:
    """Close the process-wide SQLite stores when the application shuts down."""
    from app.learning.feedback_collector import feedback_collector
    from app.learning.query_pair_store import query_pair_store
    from app.learning.rule_registry import learned_rule_registry

    _learning_store["rule_candidates"].clear()
    for store in (feedback_collector, query_pair_store, learned_rule_registry):
        try:
            store.close()
        except Exception:
            logger.warning("Failed to close %s", type(store).__name__)


def record_query(nl_text: str = "", sql_text: str = "", domain: str = "") -> None:
    """Record a new query for learning stats. Called from query.py."""
    _learning_store["total_queries"] += 1
    # Record as a query pair for learning
    if nl_text and sql_text:
        _learning_store["query_pairs"].append(
            {
                "id": (
                    f"qp_{datetime.now().strftime('%Y%m%d%H%M%S')}_"
                    f"{_learning_store['total_queries']}"
                ),
                "nl_text": nl_text,
                "sql_text": sql_text,
                "domain": domain,
                "rating": 0,
                "created_at": datetime.now().isoformat(),
            }
        )
        # Keep only last 200 pairs
        if len(_learning_store["query_pairs"]) > 200:
            _learning_store["query_pairs"] = _learning_store["query_pairs"][-200:]

        # Also record to feedback_collector for PatternAnalyzer to mine rules
        try:
            from app.learning.feedback_collector import feedback_collector

            feedback_collector.collect(
                session_id="auto",
                query_id=f"q_{_learning_store['total_queries']}",
                nl_input=nl_text,
                sql_generated=sql_text,
                sql_final=sql_text,
                rating=0,
                domain_id=domain,
            )
        except Exception:
            pass

    # Update quality trend for today
    today_str = datetime.now().strftime("%Y-%m-%d")
    existing = next((t for t in _learning_store["quality_trends"] if t["date"] == today_str), None)
    if existing:
        existing["query_count"] += 1
    else:
        _learning_store["quality_trends"].append(
            {
                "date": today_str,
                "accuracy": 0.0,
                "query_count": 1,
                "avg_response_ms": 0,
                "feedback_count": 0,
            }
        )
        # Keep last 90 days
        if len(_learning_store["quality_trends"]) > 90:
            _learning_store["quality_trends"] = _learning_store["quality_trends"][-90:]


def _sync_with_feedback_store() -> None:
    """Sync learning stats from the feedback API store."""
    try:
        from app.api.feedback import _feedback_store

        total = len(_feedback_store)
        ratings = [r["rating"] for r in _feedback_store if r.get("rating", 0) > 0]
        _learning_store["total_feedback"] = total
        _learning_store["avg_rating"] = round(sum(ratings) / len(ratings), 2) if ratings else 0.0
    except Exception:
        pass


# ── Endpoints ───────────────────────────────────────────────────────────


def _get_fresh_candidates() -> list[dict[str, Any]]:
    """Run PatternAnalyzer and return fresh candidate dicts with review status applied.

    Shared by both ``learning_stats`` and ``rule_candidates`` so the stats
    panel always reflects the real PatternAnalyzer output.

    Review-status rules:
      - Both ``approved`` and ``rejected`` statuses are preserved — reviewed
        candidates stay reviewed and don't reappear in the pending queue.
      - Only genuinely new patterns (unseen rule_ids) appear as
        ``pending_review``.
    """
    from app.learning.feedback_collector import feedback_collector
    from app.learning.pattern_analyzer import PatternAnalyzer
    from app.learning.rule_registry import learned_rule_registry

    analyzer = PatternAnalyzer(feedback_collector)
    candidates_raw = analyzer.analyze(domain="", window_days=90, min_occurrence=2)
    candidate_dicts = analyzer.to_dicts(candidates_raw)
    for d in candidate_dicts:
        if "rule_id" in d and "id" not in d:
            d["id"] = d.pop("rule_id")
        if "occurrence_count" in d:
            d["source_count"] = d.pop("occurrence_count")
        if "pattern_description" in d:
            d["description"] = d.pop("pattern_description")
        if "suggested_pattern" in d:
            d["pattern"] = d.pop("suggested_pattern")
        if "domain_id" in d:
            d["domain"] = d.pop("domain_id")

    # A durable decision takes precedence over process-local status. Retain
    # reviewed rows after their feedback falls outside the analysis window.
    try:
        decisions = {
            row.rule_id: row for row in learned_rule_registry.store.list_rules()
            if row.status in {"approved", "rejected"}
        }
    except Exception:
        logger.warning("Learned rule decisions unavailable, using in-process review status")
        previous = {r.get("id"): r for r in _learning_store["rule_candidates"]}
        for d in candidate_dicts:
            old = previous.get(d["id"], {})
            d["status"] = old.get("status", "pending_review")
            if d["status"] == "rejected" and d["source_count"] > old.get("source_count", 0):
                d["status"] = "pending_review"
        return candidate_dicts

    for d in candidate_dicts:
        decision = decisions.pop(d["id"], None)
        if decision is None or (
            decision.status == "rejected" and d["source_count"] > decision.source_count
        ):
            d["status"] = "pending_review"
        else:
            d["status"] = decision.status

    for decision in decisions.values():
        candidate_dicts.append({
            "id": decision.rule_id,
            "description": decision.description,
            "pattern": decision.pattern,
            "sql_template": decision.sql_template,
            "domain": decision.domain,
            "confidence": decision.confidence,
            "source_count": decision.source_count,
            "status": decision.status,
            "suggested_enforcement": {
                key: value for directive in decision.enforce or []
                for key, _, value in [directive.partition("=")]
            },
            "supporting_query_ids": [],
        })

    return candidate_dicts


@router.get("/learning/stats")
async def learning_stats() -> dict[str, Any]:
    """Get learning statistics.

    Uses in-memory store (populated by real-time record_query calls) as the
    primary source, with MySQL as fallback for persistence and rule candidates.
    """
    _sync_with_feedback_store()

    # Run PatternAnalyzer for real, live rule-candidate counts — the
    # in-memory store is only updated when /rule-candidates is called, so
    # reading from it here produces stale/fixed numbers in the stats panel.
    analyzed = False
    try:
        fresh = _get_fresh_candidates()
        rule_candidates_count = len(fresh)
        pending_review_count = len([c for c in fresh if c.get("status") == "pending_review"])
        approved_rules_count = len([c for c in fresh if c.get("status") == "approved"])
        analyzed = True
    except Exception as e:
        logger.warning("PatternAnalyzer failed in stats, using store: %s", e)
        rule_candidates_count = len(_learning_store["rule_candidates"])
        pending_review_count = len(
            [r for r in _learning_store["rule_candidates"] if r["status"] == "pending_review"]
        )
        approved_rules_count = len(
            [r for r in _learning_store["rule_candidates"] if r["status"] == "approved"]
        )

    result = {
        "status": "ok",
        "total_queries": _learning_store["total_queries"],
        "total_feedback": _learning_store["total_feedback"],
        "avg_rating": _learning_store["avg_rating"],
        "rule_candidates_count": rule_candidates_count,
        "pending_review_count": pending_review_count,
        "approved_rules_count": approved_rules_count,
    }

    # If in-memory has no data yet, try MySQL as fallback
    if _learning_store["total_queries"] == 0:
        try:
            from app.storage.mysql_store import get_store

            store = get_store()
            mysql_stats: dict[str, Any] | None = None
            if store is not None:
                mysql_stats = await store.get_learning_stats()
            if mysql_stats and mysql_stats.get("total_queries", 0) > 0:
                # On cold start the persisted query totals are useful, but the
                # SQL mirror may predate the candidate list just served to the UI.
                totals = ("total_queries", "total_feedback", "avg_rating")
                keys = totals if analyzed else mysql_stats
                result.update({key: mysql_stats[key] for key in keys if key in mysql_stats})
        except Exception:
            logger.warning("Learning statistics fallback unavailable")

    # MySQL's AVG() is commonly returned as Decimal. FastAPI serializes Decimal
    # values as JSON strings, while the workspace renders this field as a number.
    # Keep the API contract numeric regardless of which stats store supplied it.
    try:
        result["avg_rating"] = float(result["avg_rating"] or 0.0)
    except (TypeError, ValueError):
        result["avg_rating"] = 0.0

    return result


@router.get("/learning/query-pairs")
async def query_pairs(limit: int = 20, domain: str = "") -> dict[str, Any]:
    """Get historical NL-SQL query pairs.

    Uses in-memory store (populated by real-time record_query calls) as the
    primary source, with MySQL as fallback for persistence.
    """
    # Primary: use in-memory store (real-time data)
    pairs = _learning_store["query_pairs"]
    if domain:
        pairs = [p for p in pairs if p.get("domain") == domain]
    if pairs:
        return {
            "status": "ok",
            "pairs": list(reversed(pairs[-limit:])),
            "total": len(pairs),
        }

    # Fallback: try MySQL
    try:
        from app.storage.mysql_store import get_store

        store = get_store()
        if store is not None:
            pairs = await store.get_query_pairs(limit=limit, domain=domain)
            if pairs:
                return {
                    "status": "ok",
                    "pairs": pairs,
                    "total": len(pairs),
                }
    except Exception:
        pass

    return {
        "status": "ok",
        "pairs": [],
        "total": 0,
    }


@router.get("/learning/rule-candidates")
async def rule_candidates(status: str = "pending_review") -> dict[str, Any]:
    """Get rule candidates from feedback patterns."""
    try:
        candidate_dicts = _get_fresh_candidates()

        _learning_store["rule_candidates"] = candidate_dicts

        # Filter by requested status
        filtered = [d for d in candidate_dicts if d.get("status") == status]
        return {
            "status": "ok",
            "candidates": filtered,
            "total": len(filtered),
        }
    except Exception as e:
        logger.warning("Pattern analyzer failed, falling back: %s", e)

    # Fallback: try MySQL (only when PatternAnalyzer itself crashed)
    try:
        store = get_store()
        if store is not None:
            candidates = await store.get_rule_candidates(status=status)
            if candidates:
                # Remap MySQL columns to frontend-friendly keys
                for c in candidates:
                    if "rule_id" in c and "id" not in c:
                        c["id"] = c.pop("rule_id")
                return {
                    "status": "ok",
                    "candidates": candidates,
                    "total": len(candidates),
                }
    except Exception:
        pass

    # Fallback: in-memory store (only when PatternAnalyzer crashed)
    candidates = [r for r in _learning_store["rule_candidates"] if r["status"] == status]
    return {
        "status": "ok",
        "candidates": candidates,
        "total": len(candidates),
    }


@router.post("/learning/rule-candidates/review")
async def review_rule_candidate(rule_id: str, action: str = "approve") -> dict[str, Any]:
    """Approve or reject a rule candidate."""
    if action not in ("approve", "reject"):
        return {"status": "error", "message": f"Invalid action: {action}"}

    new_status = "approved" if action == "approve" else "rejected"

    from app.learning.rule_registry import learned_rule_registry

    def find_rule(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
        return next(
            (item for item in candidates if (item.get("id") or item.get("rule_id")) == rule_id),
            None,
        )

    candidate = find_rule(_learning_store["rule_candidates"])
    if candidate is None:
        try:
            candidate = find_rule(_get_fresh_candidates())
        except Exception:
            logger.warning("Could not refresh candidate list for review")
    # Retain legacy MySQL reviews only when their original pattern is available.
    if candidate is None:
        try:
            store = get_store()
            if store is not None:
                for status in ("pending_review", "approved", "rejected"):
                    candidate = find_rule(await store.get_rule_candidates(status=status))
                    if candidate:
                        break
        except Exception:
            logger.warning("MySQL review lookup unavailable")
    if candidate is None:
        return {"status": "error", "message": f"Rule candidate {rule_id} not found"}

    reviewed = {
        **candidate, "id": rule_id, "status": new_status,
        "domain": candidate.get("domain") or candidate.get("domain_id") or "",
    }
    if new_status == "approved" and not str(reviewed.get("pattern") or "").strip():
        return {"status": "error", "persisted": False, "message": "Rule pattern is missing"}

    # Queries consume the local registry. Publish the decision to memory and
    # mirror it to MySQL only after it has become durable there.
    if not learned_rule_registry.record_review(rule_id, new_status, reviewed):
        return {
            "status": "error",
            "persisted": False,
            "message": "Rule review was not saved. The previous decision is unchanged.",
        }
    _learning_store["rule_candidates"] = [
        r for r in _learning_store["rule_candidates"]
        if (r.get("id") or r.get("rule_id")) != rule_id
    ] + [reviewed]
    try:
        store = get_store()
        if store is not None:
            await store.save_rule_candidate(reviewed)
    except Exception:
        logger.warning("MySQL review mirror unavailable")
    return {
        "status": "ok",
        "persisted": True,
        "message": "Rule approved" if action == "approve" else "Rule rejected",
        "rule": reviewed,
    }


@router.get("/learning/quality")
async def quality_trends(days: int = 30) -> dict[str, Any]:
    """Count rated feedback by local day, independent of the current process lifetime."""
    from app.learning.feedback_collector import feedback_collector

    today = date.today()
    if days < 1 or days > today.toordinal():
        raise HTTPException(status_code=422, detail="Invalid number of calendar days")
    since = today - timedelta(days=days - 1)
    history = _learning_store["quality_trends"]
    if not history:
        try:
            store = get_store()
            if store is not None:
                history = await store.get_quality_trends(days=days)
        except Exception:
            logger.warning("Stored query totals unavailable for quality trends")

    by_day: dict[str, dict[str, Any]] = {}
    for item in history:
        key = str(item.get("date") or item.get("record_date") or "")
        if since.isoformat() <= key <= today.isoformat():
            by_day[key] = {**item, "date": key}

    try:
        rated = await asyncio.to_thread(feedback_collector.daily_ratings, since, today)
    except Exception as exc:
        logger.warning("Rating aggregation unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Rating history unavailable") from None
    for rating in rated:
        key = rating["date"]
        row = by_day.setdefault(key, {"date": key, "query_count": 0, "avg_response_ms": 0})
        row.update(rating)

    trends = [by_day[key] for key in sorted(by_day)]
    return {
        "status": "ok",
        "trends": trends,
        "days": days,
        "summary": {
            "current_accuracy": trends[-1].get("accuracy", 0) if trends else 0.0,
            "total_queries": sum(t.get("query_count", 0) for t in trends),
            "total_feedback": sum(t.get("feedback_count", 0) for t in trends),
        },
    }


@router.post("/learning/rag/refresh")
async def refresh_rag_index(db_id: str | None = None) -> dict[str, Any]:
    """Report per-database manual refresh results even for recently indexed sources."""
    from app.rag import get_index_refresher

    if db_id is not None and not db_id.strip():
        raise HTTPException(status_code=422, detail="Database ID required")
    try:
        refresher = get_index_refresher()
        if db_id is not None:
            success = await refresher.refresh(db_id)
            return {
                "status": "ok" if success else "error",
                "db_id": db_id,
                "refreshed": success,
                "refreshed_at": datetime.now().isoformat(),
            }
        results = await refresher.refresh_all(force=True)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="RAG refresh unavailable") from exc
    count = sum(results.values())
    return {
        "status": "ok" if count == len(results) else "partial" if count else "error",
        "databases_refreshed": results,
        "count": count,
        "failed": [name for name, ok in results.items() if not ok],
        "refreshed_at": datetime.now().isoformat(),
    }


@router.get("/learning/rag/stats")
async def rag_stats() -> dict[str, Any]:
    """Get RAG index statistics across all namespaces."""
    try:
        from app.rag import get_document_store, get_metric_rag, get_schema_rag

        schema_stats = get_schema_rag().stats()
        metric_stats = get_metric_rag().stats()
        doc_stats = get_document_store().stats()
        return {
            "status": "ok",
            "schema": schema_stats,
            "metrics": metric_stats,
            "documents": doc_stats,
        }
    except Exception:
        return {"status": "error", "message": "RAG statistics unavailable"}


@router.get("/learning/rag/status")
async def rag_status() -> dict[str, Any]:
    """Operator-only refresh history and live process-local Schema trust state."""
    try:
        from app.rag import get_index_refresher
        from app.rag.engine import get_schema_index_status

        schema_status = get_schema_index_status()
        return {
            "status": "ok" if schema_status["status"] == "ready" else "degraded",
            **get_index_refresher().get_refresh_status(),
            "schema_index": schema_status,
        }
    except Exception:
        return {"status": "error", "message": "RAG engine unavailable"}


@router.post("/learning/rag/clear")
async def clear_rag_index(request: Request, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Clear RAG indices to remove stale data from previously-disconnected databases.

    Request body (all optional):
        {
            "scope": "all" | "schema" | "metrics" | "documents"  # default: "all"
        }

    This is destructive: it drops all indexed schema/metric/document records
    from both LanceDB and BM25 backends. Use when stale entries from old
    database connections pollute search results.
    """
    if request.query_params or (body is not None and set(body) - {"scope"}):
        raise HTTPException(status_code=422, detail={
            "code": "INVALID_RAG_CLEAR_REQUEST",
            "message": "Use a scope body for bulk clear or the per-database Schema clear endpoint",
        })
    scope = "all"
    if isinstance(body, dict):
        scope = str(body.get("scope", "all")).lower().strip()
    if scope not in {"all", "schema", "metrics", "documents"}:
        raise HTTPException(status_code=422, detail={
            "code": "INVALID_RAG_CLEAR_REQUEST", "message": "Invalid RAG clear scope",
        })

    cleared: dict[str, dict[str, int]] = {}
    try:
        from app.rag import get_document_store, get_metric_rag, get_schema_rag

        if scope in ("all", "schema"):
            before = get_schema_rag().stats()
            get_schema_rag().clear()
            after = get_schema_rag().stats()
            cleared["schema"] = {
                "before_lancedb": before.get("lancedb_count", 0),
                "before_bm25": before.get("bm25_count", 0),
                "after_lancedb": after.get("lancedb_count", 0),
                "after_bm25": after.get("bm25_count", 0),
            }

        if scope in ("all", "metrics"):
            before = get_metric_rag().stats()
            get_metric_rag().clear()
            after = get_metric_rag().stats()
            cleared["metrics"] = {
                "before_lancedb": before.get("lancedb_count", 0),
                "before_bm25": before.get("bm25_count", 0),
                "after_lancedb": after.get("lancedb_count", 0),
                "after_bm25": after.get("bm25_count", 0),
            }

        if scope in ("all", "documents"):
            before = get_document_store().stats()
            get_document_store().clear()
            after = get_document_store().stats()
            cleared["documents"] = {
                "before_lancedb": before.get("lancedb_count", 0),
                "before_bm25": before.get("bm25_count", 0),
                "after_lancedb": after.get("lancedb_count", 0),
                "after_bm25": after.get("bm25_count", 0),
            }

        # Reset IndexRefresher's version cache so subsequent refreshes
        # re-extract schema instead of skipping due to stale hash match.
        try:
            from app.rag import get_index_refresher

            get_index_refresher().invalidate_all()
        except Exception:
            pass

        return {
            "status": "ok",
            "scope": scope,
            "cleared": cleared,
            "cleared_at": datetime.now().isoformat(),
        }
    except Exception:
        return {
            "status": "error",
            "message": "RAG clear failed",
            "cleared_at": datetime.now().isoformat(),
        }


@router.post("/learning/rag/schema/{db_id}/clear")
async def clear_schema_database_index(db_id: str) -> dict[str, object]:
    """Clear one database's Schema index, including disconnected persistent entries."""
    from app.db.schema_refresh import clear_database_schema_index
    from app.models.rag_schema import SchemaIndexWriteError
    from app.rag.engine import get_rag_engine

    try:
        engine = get_rag_engine()
    except RuntimeError:
        raise HTTPException(status_code=503, detail={
            "code": "RAG_UNAVAILABLE", "message": "RAG engine unavailable",
        }) from None
    try:
        result = await clear_database_schema_index(
            db_id, engine.schema_rag, on_cleared=engine.index_refresher.invalidate_database,
        )
    except SchemaIndexWriteError as exc:
        raise HTTPException(status_code=503, detail={
            "code": "SCHEMA_INDEX_CLEAR_FAILED", "message": str(exc), "restored": exc.restored,
        }) from None
    except Exception:
        raise HTTPException(status_code=503, detail={
            "code": "SCHEMA_INDEX_CLEAR_FAILED",
            "message": "Schema index clear failed; inspect storage and retry explicitly",
            "restored": None,
        }) from None
    return {
        "status": "cleared", "scope": "schema", "db_id": db_id,
        "removed": {"lancedb_count": result.lancedb_count, "bm25_count": result.bm25_count},
        "cleared_at": datetime.now().isoformat(),
    }
