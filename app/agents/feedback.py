"""Validate feedback and share the REST storage and learning record format."""

from __future__ import annotations

import difflib
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.agents.base import AgentResult, BaseAgent


@dataclass
class FeedbackRecord:
    """A single user feedback entry, as validated by the agent."""

    turn_id: str = ""
    rating: int = 0  # 1–5
    comment: str = ""
    original_sql: str = ""
    final_sql: str = ""
    diff_ops: list[dict[str, str]] = field(default_factory=list)
    domain_id: str = ""
    timestamp: str = ""


class FeedbackAgent(BaseAgent):
    """Agent that collects, validates, and stores user feedback.

    Validates the payload, writes the record to the same MySQL store the REST
    route uses when one is configured, and always keeps a process-local copy.
    Edited SQL is eligible for the local learning queue only when accompanied
    by the original natural-language question and a system workspace identity.

    Usage::

        agent = FeedbackAgent()
        result = await agent.record_feedback(
            turn_id="turn_123",
            rating=4,
            comment="Good query but wrong date range",
        )
    """

    name = "feedback_processor"
    description = (
        "Collect user feedback (rating, comments, SQL diffs) and persist it to the "
        "shared feedback store and submit contextual samples for review."
    )

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        super().__init__(config)
        self._records: list[FeedbackRecord] = []  # per-agent copy, lost on restart

    async def execute(self, input: Any, context: dict[str, Any]) -> AgentResult:
        """Validate and record feedback.

        Args:
            input: dict with keys:
                - ``rating`` (int) — 1–5 star rating (required)
                - ``comment`` (str) — optional free-text feedback
                - ``turn_id`` (str) — optional conversation turn ID
                - ``original_sql`` (str) — SQL before user edits
                - ``final_sql`` (str) — SQL after user edits
            context: Shared dict (session_id, domain_id, etc.).

        Returns:
            AgentResult.data = {"acknowledged": True, "record_count": N,
            "storage": "mysql" | "process_memory", "persisted": bool}.
            ``persisted`` is False whenever no MySQL store was reachable, so a
            caller can tell an acknowledged-but-ephemeral record from a stored one.
        """
        t0 = time.perf_counter()
        try:
            if not isinstance(input, dict):
                return self._error(
                    f"FeedbackAgent expects a dict input, got {type(input).__name__}",
                    latency_ms=0.0,
                )

            rating = int(input.get("rating", 0))
            if not (1 <= rating <= 5):
                return self._error(
                    f"Rating must be 1–5, got {rating}",
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )

            comment = str(input.get("comment", ""))
            turn_id = str(input.get("turn_id", ""))
            original_sql = str(input.get("original_sql", ""))
            final_sql = str(input.get("final_sql", ""))

            # Compute diff if both SQLs provided
            diff_ops: list[dict[str, str]] = []
            if original_sql and final_sql and original_sql != final_sql:
                diff_ops = self._compute_diff(original_sql, final_sql)

            domain = context.get("domain") or input.get("domain")
            domain_id = (
                context.get("domain_id") or input.get("domain_id")
                or (domain if isinstance(domain, str) else getattr(domain, "name", ""))
            )
            record = FeedbackRecord(
                turn_id=turn_id,
                rating=rating,
                comment=comment,
                original_sql=original_sql,
                final_sql=final_sql,
                diff_ops=diff_ops,
                domain_id=str(domain_id),
                timestamp=str(time.time()),
            )
            self._records.append(record)

            # Same store the REST route writes to; a missing store is reported,
            # not papered over with an unconditional "recorded".
            row = self._store_row(record, context, input)
            storage = "process_memory"
            persist_error: str | None = None
            try:
                from app.storage.mysql_store import get_store

                store = get_store()
                if store is not None:
                    await store.save_feedback(row)
                    storage = "mysql"
            except Exception as exc:  # noqa: BLE001 - memory fallback must not fail the call
                persist_error = f"{type(exc).__name__}: {exc}"

            learned = False
            if row["nl_input"] and original_sql:
                try:
                    from app.learning.feedback_collector import collect_feedback_sample

                    learned = collect_feedback_sample(row)
                except Exception:
                    learned = False
            elapsed = (time.perf_counter() - t0) * 1000
            return self._ok(
                {
                    "acknowledged": True,
                    "rating": rating,
                    "record_count": len(self._records),
                    "storage": storage,
                    "persisted": storage == "mysql",
                },
                latency_ms=round(elapsed, 2),
                has_diff=len(diff_ops) > 0,
                persist_error=persist_error,
                learning_pipeline=learned,
            )
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000
            return self._error(str(exc), latency_ms=round(elapsed, 2))

    # ── Convenience methods ────────────────────────────────────────────

    async def record_feedback(
        self,
        turn_id: str = "",
        rating: int = 0,
        comment: str = "",
        original_sql: str = "",
        final_sql: str = "",
        *,
        nl_input: str = "",
        domain_id: str = "",
        session_id: str = "",
    ) -> AgentResult:
        """Record feedback with keyword arguments (convenience wrapper)."""
        return await self.execute(
            {
                "turn_id": turn_id,
                "rating": rating,
                "comment": comment,
                "original_sql": original_sql,
                "final_sql": final_sql,
            },
            {"nl_input": nl_input, "domain_id": domain_id, "session_id": session_id},
        )

    async def extract_diff(self, original_sql: str, final_sql: str) -> list[dict[str, str]]:
        """Compute and return a diff between two SQL strings."""
        return self._compute_diff(original_sql, final_sql)

    # ── helpers ────────────────────────────────────────────────────────

    def _store_row(
        self, record: FeedbackRecord, context: dict[str, Any], payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Map the agent record onto the shape ``MySQLStore.save_feedback`` reads."""
        return {
            # Primary key: a per-process counter would collide after a restart,
            # so the suffix is random.
            "feedback_id": f"fb_agent_{uuid.uuid4().hex[:16]}",
            "query_id": record.turn_id,
            "session_id": str(context.get("session_id") or payload.get("session_id") or ""),
            "nl_input": str(
                context.get("nl_input") or payload.get("nl_input")
                or context.get("query_text") or payload.get("query_text") or ""
            ).strip(),
            "sql_generated": record.original_sql,
            "sql_final": record.final_sql,
            "rating": record.rating,
            "feedback_text": record.comment,
            "domain": record.domain_id,
        }

    @staticmethod
    def _compute_diff(original: str, revised: str) -> list[dict[str, str]]:
        """Compute a line-by-line unified diff between two SQL strings."""
        diff_lines = list(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                revised.splitlines(keepends=True),
                fromfile="original",
                tofile="revised",
            )
        )
        ops: list[dict[str, str]] = []
        for line in diff_lines:
            if line.startswith("---") or line.startswith("+++") or line.startswith("@@"):
                continue
            if line.startswith("-"):
                ops.append({"op": "remove", "line": line[1:].rstrip("\n")})
            elif line.startswith("+"):
                ops.append({"op": "add", "line": line[1:].rstrip("\n")})
            elif line.startswith(" "):
                ops.append({"op": "keep", "line": line[1:].rstrip("\n")})
        return ops

    # ── Inspection ─────────────────────────────────────────────────────

    @property
    def record_count(self) -> int:
        return len(self._records)

    def reset(self) -> None:
        """Clear all stored feedback records."""
        super().reset()
        self._records.clear()
