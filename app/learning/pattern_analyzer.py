"""Pattern analyzer — cluster SQL edits and extract candidate business rules.

See SPEC §4.6.4 (pattern analysis & rule extraction) and §5.3 (Phase 5 roadmap).

The analyzer is **rule-based** (not LLM-driven) for determinism and speed.
It parses SQL diffs into normalized operations, groups similar edits, ranks
them by frequency, and produces :class:`CandidateRule` instances for human
review.

Usage::

    from app.learning.pattern_analyzer import PatternAnalyzer
    from app.learning.feedback_collector import feedback_collector

    analyzer = PatternAnalyzer(feedback_collector)
    candidates = analyzer.analyze(domain="ecommerce", window_days=30)
    # → [CandidateRule(rule_id="cr_001", pattern_description="添加 WHERE status ...")]
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any
from uuid import uuid4

from sqlglot import TokenType, tokenize
from sqlglot.errors import TokenError

# ── CandidateRule ─────────────────────────────────────────────────────────


@dataclass
class CandidateRule:
    """A candidate business rule extracted from user edit patterns.

    Attributes:
        rule_id: Unique identifier (``cr_<uuid_hex>``).
        domain_id: The domain this rule belongs to.
        pattern_description: Human-readable description (Chinese or English).
        suggested_rule_name: Proposed name for the rule.
        suggested_pattern: Regex pattern for automatic matching.
        suggested_enforcement: Key-value directives for SQL generation.
        occurrence_count: How many times this pattern was observed.
        supporting_query_ids: Query IDs that support this rule.
        confidence: 0.0–1.0 score based on frequency and consistency.
        status: ``pending_review``, ``approved``, or ``rejected``.
        created_at: ISO-8601 timestamp.
    """

    rule_id: str = field(default_factory=lambda: f"cr_{uuid4().hex[:8]}")
    domain_id: str = ""
    pattern_description: str = ""
    suggested_rule_name: str = ""
    suggested_pattern: str = ""
    sql_template: str = ""
    suggested_enforcement: dict[str, str] = field(default_factory=dict)
    occurrence_count: int = 0
    supporting_query_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0
    status: str = "pending_review"
    created_at: str = ""


# ── diff parsing helpers ──────────────────────────────────────────────────


_AGGREGATES = {"COUNT", "SUM", "AVG", "MAX", "MIN"}
_CLAUSES = {
    "SELECT", "WHERE", "AND", "OR", "ORDER BY", "GROUP BY", "HAVING", "LIMIT", "JOIN",
    "UNION", "OFFSET", "ASC", "DESC", "LEFT", "RIGHT", "INNER", "OUTER", "CROSS", "FULL",
}
# Preserve the existing feedback noise filter, but never apply it inside literals.
_INVALID_TOKENS = {"==", "WHER", "SELEC", "FORM", "FORMM", "UPDTE", "DELTE"}


def _sql_tokens(sql: str) -> list[str]:
    """Drop true comments and whitespace while retaining quoted text byte for byte."""
    try:
        tokens = tokenize(sql, read="sqlite")
    except TokenError:
        # A malformed edit must not prevent review of the other feedback records.
        return []

    parts: list[str] = []
    for token in tokens:
        kind = token.token_type
        if kind == TokenType.IDENTIFIER or kind.name.endswith("STRING"):
            parts.append(sql[token.start : token.end + 1])
        elif kind == TokenType.VAR and token.text.upper() not in _AGGREGATES:
            parts.append(token.text.lower())
        else:
            parts.append(token.text.upper())

    if parts and parts[-1] == ";":
        parts.pop()
    return [] if ";" in parts else parts


def _single_clause(short: list[str], long: list[str]) -> list[str] | None:
    """Prefer a whole inserted clause when predicates share a column or prefix."""
    size = len(long) - len(short)
    if size <= 0:
        return None
    # The common prefix and suffix may overlap. A split in that overlap
    # removes exactly the inserted tokens without touching the original query.
    end = len(short)
    while end and short[end - 1] == long[end - 1 + size]:
        end -= 1
    for start in range(len(short) + 1):
        if start >= end:
            if long[start] in _CLAUSES:
                return long[start : start + size]
            # WHERE <new> AND <old> shares its WHERE with the old query.
            # Attribute the trailing connective to the new first predicate.
            if start and long[start - 1] == "WHERE" and long[start + size - 1] in {"AND", "OR"}:
                return [long[start + size - 1], *long[start : start + size - 1]]
        if start == len(short) or short[start] != long[start]:
            break
    return None


def _format_fragment(parts: list[str]) -> str:
    """Keep common templates stable, e.g. WHERE o.status = 'paid' and SUM(."""
    pieces: list[str] = []
    previous = ""
    for part in parts:
        if previous and part not in {")", ".", ","} and previous not in {"(", "."} and not (
            part == "(" and previous in _AGGREGATES
        ):
            pieces.append(" ")
        pieces.append(part)
        previous = part
    return "".join(pieces)


def _classify_fragment(parts: list[str], action: str) -> dict[str, Any] | None:
    if not parts or all(part in {"(", ")", ",", "."} for part in parts):
        return None

    keyword = "OTHER"
    if parts[0] in {"WHERE", "AND", "OR"}:
        keyword = parts[0]
    elif any(a in _AGGREGATES and b == "(" for a, b in pairwise(parts)):
        keyword = "AGGREGATE"
    else:
        for clause in ("JOIN", "GROUP BY", "ORDER BY", "HAVING"):
            if clause in parts:
                keyword = clause.replace(" ", "_")
                break

    op: dict[str, Any] = {
        "type": action, "keyword": keyword, "raw_text": _format_fragment(parts),
    }
    for i, (column, operator) in enumerate(pairwise(parts)):
        if operator not in {"=", "!=", ">=", "<=", "<>", ">", "<"}:
            continue
        if re.fullmatch(r"\w+", column):
            op["column"] = column.lower()
            if i >= 2 and parts[i - 1] == "." and re.fullmatch(r"\w+", parts[i - 2]):
                op["table"] = parts[i - 2].lower()
            break
    return op


def _parse_diff_operations(sql_before: str, sql_after: str) -> list[dict[str, Any]]:
    """Compare SQL tokens so layout changes cannot create whole-query rules."""
    if not sql_before or not sql_after:
        return []
    before, after = _sql_tokens(sql_before), _sql_tokens(sql_after)
    if not before or not after or before == after:
        return []
    if any(t.upper() in _INVALID_TOKENS for t in after):
        return []
    if after[: len(before)] == before and _CLAUSES.isdisjoint(after[len(before) :]):
        return []  # Unstructured trailing input, e.g. "SELECT 1 111".

    if added := _single_clause(before, after):
        fragments = [(added, "add")]
    elif removed := _single_clause(after, before):
        fragments = [(removed, "remove")]
    else:
        fragments = []
        matcher = difflib.SequenceMatcher(None, before, after)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != "equal":
                fragments.extend(((before[i1:i2], "remove"), (after[j1:j2], "add")))
    return [op for parts, action in fragments if (op := _classify_fragment(parts, action))]


def _normalize_operation(op: dict[str, Any]) -> str:
    """Convert an operation dict to a normalized key for clustering.

    Example: ``"ADD_WHERE_orders_status"``.
    """
    parts = [op.get("type", "?"), op.get("keyword", "?"), op.get("table", ""), op.get("column", "")]
    return "_".join(p for p in parts if p).upper()


# ── PatternAnalyzer ───────────────────────────────────────────────────────


class PatternAnalyzer:
    """Analyze feedback records to discover edit patterns and extract rules.

    The analyzer reads from a :class:`FeedbackCollector`, parses SQL diffs,
    clusters similar operations, ranks clusters by frequency, and produces
    :class:`CandidateRule` instances for human review.
    """

    def __init__(self, feedback_collector: Any = None) -> None:
        """Initialise with an optional feedback collector.

        Args:
            feedback_collector: A :class:`FeedbackCollector` instance.
                If ``None``, lazily import the module-level singleton.
        """
        self._collector = feedback_collector

    @property
    def collector(self) -> Any:
        if self._collector is None:
            from app.learning.feedback_collector import feedback_collector

            self._collector = feedback_collector
        return self._collector

    # ── analyze ───────────────────────────────────────────────────────

    def analyze(
        self,
        domain: str = "",
        window_days: int = 30,
        min_occurrence: int = 1,
    ) -> list[CandidateRule]:
        """Run the full analysis pipeline: cluster → rank → produce candidates.

        Args:
            domain: Optional domain filter.
            window_days: Look-back window in days (approximate).
            min_occurrence: Minimum cluster size to become a candidate rule.

        Returns:
            List of :class:`CandidateRule` sorted by confidence descending.
        """
        clusters = self.cluster_edits(domain=domain, window_days=window_days)
        ranked = self.rank_candidates(clusters)
        return [c for c in ranked if c.occurrence_count >= min_occurrence]

    # ── cluster ───────────────────────────────────────────────────────

    def cluster_edits(
        self, domain: str = "", window_days: int = 30
    ) -> dict[str, list[dict[str, Any]]]:
        """Group feedback records by normalized edit pattern.

        Args:
            domain: Optional domain filter.
            window_days: Look-back window in days (filters by ``created_at``).

        Returns:
            Dict mapping normalized operation key → list of operation records
            (each with ``feedback_id``, ``query_id``, ``op``, ``nl_input``,
            ``sql_generated``, ``sql_final``).
        """
        records = self.collector.get_recent(limit=500, domain=domain)

        from datetime import UTC, datetime, timedelta

        cutoff = datetime.now(UTC) - timedelta(days=window_days)

        clusters: dict[str, list[dict[str, Any]]] = {}

        for rec in records:
            # Time filter
            try:
                ts = datetime.fromisoformat(rec.get("created_at", ""))
                if ts < cutoff:
                    continue
            except (ValueError, TypeError):
                pass

            sql_gen = rec.get("sql_generated", "")
            sql_final = rec.get("sql_final", "")
            if not sql_final or sql_gen == sql_final:
                continue

            # ── Guard against spurious "edits" (test residue / data
            # inconsistency). These filters prevent PatternAnalyzer from
            # generating fake rule candidates from corrupted records. ──

            # An edit without a question must never produce a match-all rule.
            nl_input = unicodedata.normalize("NFC", rec.get("nl_input") or "").strip()
            if not nl_input:
                continue
            domain_id = rec.get("domain_id") or "default"
            question = " ".join(nl_input.split()).lower()

            ops = _parse_diff_operations(sql_gen, sql_final)
            seen: set[str] = set()
            for op in ops:
                # Keep conflicting literal values distinct. One feedback record
                # counts once per edit even if a clause is repeated in its SQL.
                key = json.dumps(
                    [domain_id, question, _normalize_operation(op), op.get("raw_text", "")],
                    ensure_ascii=False,
                )
                if key in seen:
                    continue
                seen.add(key)
                clusters.setdefault(key, []).append(
                    {
                        "feedback_id": rec.get("id", ""),
                        "query_id": rec.get("query_id", ""),
                        "op": op,
                        "nl_input": nl_input,
                        "sql_generated": sql_gen,
                        "sql_final": sql_final,
                        "domain_id": domain_id,
                    }
                )

        return clusters

    # ── rank & extract ────────────────────────────────────────────────

    def rank_candidates(self, clusters: dict[str, list[dict[str, Any]]]) -> list[CandidateRule]:
        """Convert clusters into ranked :class:`CandidateRule` instances.

        Ranking score = log(occurrence_count) × consistency_bonus, where
        consistency_bonus = 1.0 if all operations in the cluster are the
        same type, 0.8 otherwise.

        Args:
            clusters: Output from :meth:`cluster_edits`.

        Returns:
            List of CandidateRule sorted by confidence descending.
        """
        import math
        from datetime import UTC, datetime

        candidates: list[CandidateRule] = []

        for key, items in clusters.items():
            if len(items) < 2:  # a single edit is noise, not a repeating pattern
                continue

            first = items[0]
            op_type = first["op"].get("keyword", "OTHER")
            table = first["op"].get("table", "")
            column = first["op"].get("column", "")
            add_remove = first["op"].get("type", "")
            raw_text = first["op"].get("raw_text", "")

            # Build human-readable description
            if add_remove == "add":
                desc = f"添加 {op_type}"
                if raw_text:
                    desc = f"用户添加了: {raw_text[:80]}"
                elif table and column:
                    desc += f" {table}.{column}"
                elif column:
                    desc += f" {column}"
            elif add_remove == "remove":
                desc = f"移除 {op_type}"
                if raw_text:
                    desc = f"用户移除了: {raw_text[:80]}"
                elif column:
                    desc += f" {column}"
            else:
                desc = f"修改 {op_type}"
                if raw_text:
                    desc = f"用户修改了: {raw_text[:80]}"

            # Check consistency
            types_in_cluster = {it["op"].get("keyword") for it in items}
            consistency = 1.0 if len(types_in_cluster) == 1 else 0.8

            # Score
            count = len(items)
            confidence = round(min(math.log(count + 1) / math.log(10) * consistency, 1.0), 2)

            # Build enforcement suggestion
            enforcement: dict[str, str] = {}
            if op_type in ("WHERE", "AND", "OR") and add_remove == "add":
                enforcement["require_where"] = "true"
                if column:
                    enforcement["require"] = column
            elif op_type == "AGGREGATE" and add_remove == "add":
                if aggregate := re.search(r"(?i)\b(SUM|COUNT|AVG|MAX|MIN)\(", raw_text):
                    enforcement["require"] = aggregate.group(0)

            # Build SQL template from the raw text fragment
            sql_template = raw_text if raw_text else (column or "")

            words = (first.get("nl_input") or "").split()
            pattern = r"\s+".join(re.escape(word) for word in words)
            digest = hashlib.sha256(key.encode()).hexdigest()[:24]
            rule = CandidateRule(
                rule_id=f"cr_{digest}",
                domain_id=first.get("domain_id", ""),
                pattern_description=desc,
                suggested_rule_name=f"auto_{op_type.lower()}_{digest}",
                suggested_pattern=rf"^\s*{pattern}\s*$" if words else r"(?!)",
                sql_template=sql_template,
                suggested_enforcement=enforcement,
                occurrence_count=count,
                supporting_query_ids=[it["query_id"] for it in items if it.get("query_id")],
                confidence=confidence,
                created_at=datetime.now(UTC).isoformat(),
            )
            candidates.append(rule)

        candidates.sort(key=lambda c: c.confidence, reverse=True)
        return candidates

    # ── review queue ──────────────────────────────────────────────────

    def get_review_queue(
        self,
        domain: str = "",
        status: str = "pending_review",
        limit: int = 50,
    ) -> list[CandidateRule]:
        """Get the current rule review queue.

        This is a convenience wrapper around :meth:`analyze` that also
        handles caching of previously seen candidates in a simple JSON
        sidecar file.

        Args:
            domain: Optional domain filter.
            status: Filter by status (``pending_review``, ``approved``, ``rejected``).
            limit: Maximum candidates to return.

        Returns:
            List of CandidateRule sorted by confidence descending.
        """
        # Always run fresh analysis; in production this would cache
        candidates = self.analyze(domain=domain)
        return [c for c in candidates if c.status == status][:limit]

    # ── persistence helpers ───────────────────────────────────────────

    def to_dicts(self, candidates: list[CandidateRule]) -> list[dict[str, Any]]:
        """Serialize candidates to JSON-safe dicts."""
        from dataclasses import asdict

        return [asdict(c) for c in candidates]

    @staticmethod
    def from_dicts(data: list[dict[str, Any]]) -> list[CandidateRule]:
        """Deserialize dicts back to CandidateRule instances."""
        return [
            CandidateRule(
                rule_id=d.get("rule_id", ""),
                domain_id=d.get("domain_id", ""),
                pattern_description=d.get("pattern_description", ""),
                suggested_rule_name=d.get("suggested_rule_name", ""),
                suggested_pattern=d.get("suggested_pattern", ""),
                sql_template=d.get("sql_template", ""),
                suggested_enforcement=d.get("suggested_enforcement", {}),
                occurrence_count=d.get("occurrence_count", 0),
                supporting_query_ids=d.get("supporting_query_ids", []),
                confidence=d.get("confidence", 0.0),
                status=d.get("status", "pending_review"),
                created_at=d.get("created_at", ""),
            )
            for d in data
        ]
