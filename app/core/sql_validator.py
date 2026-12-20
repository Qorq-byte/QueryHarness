"""SQL Validator — multi-stage SQL validation pipeline.

See SPEC §4.5.1 and implementation-plan §4.7.4 for the full specification.

All five steps are implemented:
  1. Syntax parsing (sqlglot dialect-aware)                    — blocking
  2. Schema reference validation (table/column existence)      — blocking
  3. Type compatibility check (comparison operands)            — warnings only
  4. Performance analysis (static EXPLAIN-style heuristics)    — warnings only
  5. Business rule validation (BusinessRule pattern/enforce)   — warnings only

Per the validation state machine, only Steps 1–2 affect ``passed``;
Steps 3–5 contribute warnings that reduce the score without blocking.
"""

from __future__ import annotations

import re
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.scope import Scope, traverse_scope

from app.core.schema_validation import qualify_schema_references
from app.db.dialect_adapter import PRESET_DIALECTS
from app.knowledge.rule_engine import _match_pattern
from app.models.query import PlanAnalysis, ValidationReport
from app.models.schema import SchemaSnapshot
from app.security.sql_policy import require_read_query

# sqlglot-recognised dialect names (lowercase keys)
_SQLGLOT_DIALECTS: set[str] = {d.name.lower() for d in sqlglot.Dialects if d.name != "DIALECT"}


def requires_clarification(sql: str) -> bool:
    """A generated draft carrying the clarification marker is never executable."""
    return any(
        line.lstrip().upper().startswith("-- CLARIFICATION:") for line in sql.splitlines()
    )


def _read_dialect(dialect: str) -> str | None:
    """Return a sqlglot-compatible dialect string, or ``None`` for default."""
    d = dialect.lower()
    preset = PRESET_DIALECTS.get(d)
    if preset is not None:
        d = preset.dialect
    if d in ("ansi", "standard", "sql", "generic", ""):
        return None
    if d in _SQLGLOT_DIALECTS:
        return d
    return None


def _base_type(declared: str) -> str:
    """Normalize precision, type spelling and integer signedness consistently."""
    text = re.sub(r"\([^()]*\)", "", declared.upper()).strip()
    text = re.sub(r"\b(?:UNSIGNED|SIGNED|ZEROFILL)\b", "", text).replace(" ", "")
    return _BASE_TYPE.get(text, text)


def _column_types(expression: exp.Expr, schema: SchemaSnapshot) -> dict[int, str]:
    """Resolve each column occurrence in its own scope.

    SQLGlot traverses child scopes first. Only direct projections of known
    types flow through derived tables or CTEs. Ambiguous or computed values
    stay unknown rather than inheriting an unrelated same-name column.
    """
    result: dict[int, str] = {}
    tables: dict[str, dict[str, str]] = {}
    projections: dict[Scope, dict[str, str]] = {}

    def columns_for(source: exp.Table | Scope) -> dict[str, str]:
        if isinstance(source, Scope):
            return projections.get(source, {})
        name = source.name
        if name not in tables:
            table = schema.tables.get(name)
            if table is None:
                folded = name.casefold()
                table = next((t for k, t in schema.tables.items() if k.casefold() == folded), None)
            tables[name] = {c.name: c.type for c in table.columns} if table else {}
        return tables[name]

    for scope in traverse_scope(expression):
        sources = {
            alias: columns_for(source)
            for alias, (_, source) in scope.selected_sources.items()
        }
        for column in scope.columns:
            candidates = [sources.get(column.table, {})] if column.table else list(sources.values())
            matches = []
            for columns in candidates:
                if column.name in columns:
                    matches.append(columns[column.name])
                else:
                    folded = column.name.casefold()
                    matches.extend(t for k, t in columns.items() if k.casefold() == folded)
            if len(matches) == 1:
                result[id(column)] = matches[0]
        if isinstance(scope.expression, exp.Select):
            projections[scope] = {
                item.alias_or_name: result[id(item.unalias())]
                for item in scope.expression.expressions if id(item.unalias()) in result
            }
    return result


def _operand_type(node: exp.Expr, columns: dict[int, str]) -> str | None:
    if isinstance(node, exp.Column):
        return columns.get(id(node))
    if isinstance(node, exp.Literal):
        return "VARCHAR" if node.is_string else ("INTEGER" if node.is_int else "DECIMAL")
    if isinstance(node, exp.Boolean):
        return "BOOLEAN"
    if isinstance(node, exp.Neg | exp.Paren):
        return _operand_type(node.this, columns)
    return None


class SQLValidator:
    """Multi-stage SQL validation — each step is independent and skippable.

    Usage::

        validator = SQLValidator()
        report = await validator.validate(sql, schema)
        if not report.passed:
            print(report.syntax_errors)
    """

    def __init__(self, dialect: str = "") -> None:
        self.dialect = _read_dialect(dialect) or ""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def validate(
        self,
        sql: str,
        schema: SchemaSnapshot | None = None,
        business_rules: list[Any] | None = None,
        *,
        rules: list[Any] | None = None,
        skip_syntax: bool = False,
        skip_schema: bool = False,
        skip_types: bool = False,
        skip_performance: bool = False,
        skip_rules: bool = False,
    ) -> ValidationReport:
        """Run the 5-stage validation pipeline.

        Args:
            sql: The SQL string to validate.
            schema: Optional database schema for reference checks.
            business_rules: Business rules for Step 5 (legacy positional alias).
            rules: Business rules for Step 5; takes precedence over
                ``business_rules`` when both are given.
            skip_syntax: Skip detailed syntax diagnostics; read-only policy remains mandatory.
            skip_schema: Skip schema reference check (Step 2).
            skip_types: Skip type compatibility check (Step 3).
            skip_performance: Skip performance analysis (Step 4).
            skip_rules: Skip business rule validation (Step 5).

        Returns:
            A ``ValidationReport`` with per-stage results and overall score.
        """
        syntax_ok = True
        syntax_errors: list[str] = []
        schema_valid = True
        schema_errors: list[str] = []
        type_valid = True
        type_errors: list[str] = []
        warnings: list[str] = []

        # Share one private tree across diagnostics. The mandatory read-only
        # policy independently parses the original SQL, including lexical checks.
        expression, parse_errors = self._parse_query(sql)
        if not skip_syntax:
            syntax_errors = parse_errors
            syntax_ok = not syntax_errors
        # The read-only policy is mandatory even when detailed syntax checking is skipped.
        if syntax_ok:
            try:
                require_read_query(sql, _read_dialect(self.dialect) or "")
            except ValueError as exc:
                syntax_ok = False
                syntax_errors.append(f"READ_ONLY_ERROR: {exc}")
        warnings.extend(syntax_errors)

        # Qualification can expand SELECT * and rewrite table aliases. Capture
        # performance hints from the original tree before qualification.
        perf_warnings = (
            self._analyze_performance([expression])
            if expression is not None and not skip_performance else []
        )
        if not skip_schema and schema is not None and expression is not None:
            schema_valid, schema_errors = qualify_schema_references(
                expression, schema, _read_dialect(self.dialect)
            )
            if schema_errors:
                warnings.extend(schema_errors)

        # Step 3 — Type compatibility
        if not skip_types and schema is not None and schema_valid and expression is not None:
            type_valid, type_errors = self._check_types(expression, schema)
            if type_errors:
                warnings.extend(type_errors)

        # Steps 1–3 warnings carry the standard score penalty
        hard_warning_count = len(warnings)

        # Step 4 — Performance analysis (static heuristics, non-blocking)
        plan_analysis: PlanAnalysis | None = None
        if not skip_performance:
            plan_analysis = PlanAnalysis(
                has_full_scan=any("full table scan" in w for w in perf_warnings),
                warnings=perf_warnings,
            )
            warnings.extend(perf_warnings)

        # Step 5 — Business rules (non-blocking)
        business_valid = True
        business_warnings: list[str] = []
        effective_rules = rules if rules is not None else business_rules
        if not skip_rules and effective_rules:
            business_warnings = self._check_rules(sql, effective_rules)
            business_valid = len(business_warnings) == 0
            warnings.extend(business_warnings)

        # Steps 4–5 warnings are advisory → lighter score penalty
        soft_warning_count = len(warnings) - hard_warning_count

        draft = requires_clarification(sql)
        if draft:
            warnings.append("需求或结构信息不足，请补充 CLARIFICATION 指定的信息")
        passed = not draft and len(syntax_errors) == 0 and len(schema_errors) == 0
        score = self._calculate_score(passed, hard_warning_count, soft_warning_count)

        return ValidationReport(
            passed=passed,
            syntax_ok=syntax_ok,
            syntax_errors=syntax_errors,
            schema_valid=schema_valid,
            schema_errors=schema_errors,
            type_valid=type_valid,
            type_errors=type_errors,
            plan_analysis=plan_analysis,
            business_valid=business_valid,
            business_warnings=business_warnings,
            warnings=warnings,
            score=score,
        )

    # ------------------------------------------------------------------
    # Step 1 — Syntax parsing
    # ------------------------------------------------------------------

    def _parse_query(self, sql: str) -> tuple[exp.Expr | None, list[str]]:
        if not sql or not sql.strip():
            return None, ["SYNTAX_ERROR: Empty SQL statement"]
        try:
            parsed = sqlglot.parse(sql, error_level=ErrorLevel.RAISE, read=self.dialect or None)
        except (SqlglotError, ValueError) as exc:
            return None, [f"SYNTAX_ERROR: {exc}"]
        statements = [s for s in parsed if not isinstance(s, exp.Semicolon)]
        if not statements or statements[0] is None:
            return None, ["SYNTAX_ERROR: Unable to parse SQL — empty result"]
        if len(statements) != 1 or not isinstance(statements[0], exp.Query):
            return None, ["READ_ONLY_ERROR: Expected one SELECT query"]
        expression = statements[0]
        if any(not node.expressions for node in expression.find_all(exp.Select)):
            return None, ["SYNTAX_ERROR: SELECT requires a projection"]
        return expression, []

    def _check_types(
        self, expression: exp.Expr, schema: SchemaSnapshot,
    ) -> tuple[bool, list[str]]:
        """Report incompatible operands and non-numeric SUM/AVG inputs."""
        try:
            columns = _column_types(expression, schema)
        except (SqlglotError, ValueError):
            # Schema diagnostics own invalid or ambiguous source names.
            return True, []
        warnings: list[str] = []
        errors: list[str] = []

        def compare(left: exp.Expr, right: exp.Expr, op: str) -> None:
            a = _operand_type(left, columns)
            b = _operand_type(right, columns)
            if a and b and not self._types_compatible(a, b):
                warnings.append(
                    f"TYPE_WARNING: Comparing {a} with {b} in '{left.sql()} {op} {right.sql()}'"
                )

        for node in expression.walk():
            if isinstance(node, exp.EQ | exp.NEQ | exp.GT | exp.GTE | exp.LT | exp.LTE | exp.Like):
                compare(node.left, node.right, type(node).__name__)
            elif isinstance(node, exp.Between):
                for key in ("low", "high"):
                    bound = node.args.get(key)
                    if isinstance(bound, exp.Expr):
                        compare(node.this, bound, "BETWEEN")
            elif isinstance(node, exp.Sum | exp.Avg):
                operand = node.this
                if isinstance(operand, exp.Distinct) and len(operand.expressions) == 1:
                    operand = operand.expressions[0]
                if isinstance(operand, exp.Column):
                    declared = columns.get(id(operand))
                    if declared and _base_type(declared) not in _NUMERIC_TYPES:
                        errors.append(
                            f"TYPE_ERROR: {node.sql_name()}({operand.name}) applied to "
                            f"non-numeric column of type {declared}"
                        )
        return not errors, warnings + errors

    @staticmethod
    def _types_compatible(type_a: str, type_b: str) -> bool:
        """Heuristic type compatibility check.

        Types are considered compatible if they share the same broad
        category: numeric, string, temporal, boolean, or binary.

        This is deliberately conservative — it raises warnings for
        cross-category comparisons (e.g., INT vs VARCHAR) but allows
        implicit conversions within a category.
        """
        a_base, b_base = _base_type(type_a), _base_type(type_b)

        # Same category → compatible
        return any(a_base in category and b_base in category for category in _TYPE_CATEGORIES)

    # ------------------------------------------------------------------
    # Step 4 — Performance analysis (static heuristics)
    # ------------------------------------------------------------------

    def _analyze_performance(self, parsed: list[exp.Expr]) -> list[str]:
        """Static EXPLAIN-style performance heuristics — no DB connection.

        Detects common performance hazards:
          - Missing WHERE clause on a FROM query (full table scan risk)
          - ``SELECT *`` (no column pruning)
          - ``LIKE '%...'`` leading wildcard (index cannot be used)
          - Non-aggregate query without LIMIT (unbounded result set)
          - JOIN without ON/USING condition (cartesian product)

        Returns:
            List of ``PERF_WARNING: ...`` strings (never blocks validation).
        """
        warnings: list[str] = []
        for statement in parsed:

            has_from = statement.find(exp.From) is not None

            # 1. No WHERE + has FROM → full table scan risk
            if has_from and statement.find(exp.Where) is None:
                warnings.append("PERF_WARNING: No WHERE clause, potential full table scan")

            # 2. SELECT * → no column pruning
            if self._has_star_projection(statement):
                warnings.append(
                    "PERF_WARNING: SELECT * fetches all columns; specify only the columns you need"
                )

            # 3. LIKE with leading wildcard → index cannot be used
            for like in statement.find_all(exp.Like, exp.ILike):
                pattern = like.expression
                if (
                    isinstance(pattern, exp.Literal)
                    and pattern.is_string
                    and str(pattern.this).startswith("%")
                ):
                    warnings.append(
                        f"PERF_WARNING: Leading wildcard LIKE '{pattern.this}' prevents index usage"
                    )

            # 4. Non-aggregate query without LIMIT → unbounded result set
            is_aggregate = (
                statement.find(exp.Group) is not None or statement.find(exp.AggFunc) is not None
            )
            if has_from and not is_aggregate and statement.find(exp.Limit) is None:
                warnings.append(
                    "PERF_WARNING: No LIMIT on non-aggregate query; result set size is unbounded"
                )

            # 5. JOIN without ON/USING → cartesian product
            for join in statement.find_all(exp.Join):
                if (join.method or "").upper() == "NATURAL":
                    continue  # NATURAL JOIN carries an implicit condition
                if not join.args.get("on") and not join.args.get("using"):
                    warnings.append(
                        f"PERF_WARNING: JOIN on '{join.this.sql()}' has no "
                        f"ON/USING condition; potential cartesian product"
                    )

        return warnings

    @staticmethod
    def _has_star_projection(statement: exp.Expr) -> bool:
        """True if any SELECT in the statement projects ``*`` or ``t.*``."""
        for select in statement.find_all(exp.Select):
            for projection in select.expressions:
                if isinstance(projection, exp.Star):
                    return True
                if isinstance(projection, exp.Column) and isinstance(projection.this, exp.Star):
                    return True
        return False

    # ------------------------------------------------------------------
    # Step 5 — Business rule validation
    # ------------------------------------------------------------------

    def _check_rules(self, sql: str, rules: list[Any]) -> list[str]:
        """Validate SQL against business rules (non-blocking).

        Reuses the pattern matcher from :mod:`app.knowledge.rule_engine`.
        For each :class:`~app.models.domain.BusinessRule`:

        - A rule with a ``pattern`` applies when the pattern matches the SQL
          (case-insensitive regex). A rule without a pattern applies always.
        - If an applicable rule has ``enforce`` directives, each unmet
          directive yields a ``RULE_WARNING``.
        - If an applicable rule has *no* directives, the pattern match itself
          flags the rule (the pattern describes a discouraged construct).

        Returns:
            List of ``RULE_WARNING: ...`` strings (never blocks validation).
        """
        warnings: list[str] = []

        for rule in rules or []:
            pattern = getattr(rule, "pattern", "") or ""
            enforce = getattr(rule, "enforce", None) or []
            rule_id = getattr(rule, "id", "?")
            description = getattr(rule, "description", "")

            if pattern:
                score, _groups = _match_pattern(pattern, sql)
                if score <= 0.0:
                    continue  # rule does not apply to this SQL
                if not enforce:
                    warnings.append(f"RULE_WARNING: [{rule_id}] Rule triggered: {description}")
                    continue

            for directive in enforce:
                unmet = self._check_enforcement(sql, directive)
                if unmet:
                    warnings.append(f"RULE_WARNING: [{rule_id}] {unmet}")

        return warnings

    @staticmethod
    def _check_enforcement(sql: str, directive: str) -> str | None:
        """Check a single ``key=value`` enforcement directive against SQL.

        Supported directives:
          - ``require=<token>``       — SQL must contain the token
          - ``forbid=<token>``        — SQL must not contain the token
          - ``require_where=true``    — SQL must have a WHERE clause
          - ``require_limit=true``    — SQL must have a LIMIT clause
          - ``require_time_range=true`` — SQL must filter on a time column
          - ``precision=<n>``         — SQL must use ROUND(...)

        Unknown directive keys are ignored (informational only, e.g.
        ``timezone=Asia/Shanghai`` guides generation, not validation).

        Returns:
            A violation message, or ``None`` if the directive is satisfied.
        """
        key, _, value = directive.partition("=")
        key = key.strip().lower()
        value = value.strip()
        upper_sql = sql.upper()

        match key:
            case "require":
                if value and value.upper() not in upper_sql:
                    return f"Required expression '{value}' missing from SQL"
            case "forbid":
                if value and value.upper() in upper_sql:
                    return f"Forbidden expression '{value}' present in SQL"
            case "require_where":
                if value.lower() == "true" and not re.search(r"\bWHERE\b", sql, re.IGNORECASE):
                    return "WHERE clause required but missing"
            case "require_limit":
                if value.lower() == "true" and not re.search(r"\bLIMIT\b", sql, re.IGNORECASE):
                    return "LIMIT clause required but missing"
            case "require_time_range":
                if value.lower() == "true" and not re.search(
                    r"(?:date|time|created|updated)\w*\s*(?:=|>|<|>=|<=|BETWEEN)",
                    sql,
                    re.IGNORECASE,
                ):
                    return "Time range filter required but missing"
            case "precision":
                if value and not re.search(r"\bROUND\s*\(", sql, re.IGNORECASE):
                    return f"Precision {value} required — use ROUND(...)"

        return None

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    @staticmethod
    def _calculate_score(passed: bool, warning_count: int, soft_warning_count: int = 0) -> float:
        """Compute a validation score (0.0 – 1.0).

        - Passed, 0 warnings  → 1.0
        - Passed, N warnings  → 1.0 - 0.05 * N - 0.02 * soft (min 0.5)
        - Not passed          → 0.0

        Steps 1–3 warnings carry the standard 0.05 penalty; advisory
        Steps 4–5 warnings (``soft_warning_count``) deduct only 0.02 each.
        """
        if not passed:
            return 0.0
        return max(0.5, 1.0 - 0.05 * warning_count - 0.02 * soft_warning_count)


# ── Type category tables ───────────────────────────────────────────────

# Map common SQL type names to canonical base types
_BASE_TYPE: dict[str, str] = {
    # Integers
    "INT": "INTEGER",
    "INTEGER": "INTEGER",
    "BIGINT": "INTEGER",
    "SMALLINT": "INTEGER",
    "TINYINT": "INTEGER",
    "MEDIUMINT": "INTEGER",
    "SERIAL": "INTEGER",
    "BIGSERIAL": "INTEGER",
    "INT2": "INTEGER",
    "INT4": "INTEGER",
    "INT8": "INTEGER",
    # Floats
    "FLOAT": "FLOAT",
    "REAL": "FLOAT",
    "DOUBLE": "FLOAT",
    "DOUBLEPRECISION": "FLOAT",
    "FLOAT4": "FLOAT",
    "FLOAT8": "FLOAT",
    # Decimal
    "DECIMAL": "DECIMAL",
    "NUMERIC": "DECIMAL",
    "DEC": "DECIMAL",
    "NUMBER": "DECIMAL",
    "MONEY": "DECIMAL",
    # Strings
    "VARCHAR": "STRING",
    "CHAR": "STRING",
    "TEXT": "STRING",
    "NVARCHAR": "STRING",
    "NCHAR": "STRING",
    "CLOB": "STRING",
    "STRING": "STRING",
    "UUID": "STRING",
    "ENUM": "STRING",
    "NAME": "STRING",
    # Temporal
    "DATE": "TEMPORAL",
    "TIME": "TEMPORAL",
    "TIMESTAMP": "TEMPORAL",
    "TIMESTAMPTZ": "TEMPORAL",
    "TIMETZ": "TEMPORAL",
    "DATETIME": "TEMPORAL",
    "INTERVAL": "TEMPORAL",
    # Boolean
    "BOOL": "BOOLEAN",
    "BOOLEAN": "BOOLEAN",
    # Binary
    "BLOB": "BINARY",
    "BYTEA": "BINARY",
    "BINARY": "BINARY",
    "VARBINARY": "BINARY",
    # JSON
    "JSON": "JSON",
    "JSONB": "JSON",
}

_NUMERIC_TYPES = {"INTEGER", "FLOAT", "DECIMAL"}

_TYPE_CATEGORIES: list[set[str]] = [
    _NUMERIC_TYPES,
    {"STRING", "JSON"},  # text-like
    {"TEMPORAL"},  # time
    {"BOOLEAN"},  # bool
    {"BINARY"},  # binary
]
