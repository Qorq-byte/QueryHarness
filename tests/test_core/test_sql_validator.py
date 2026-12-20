"""Tests for SQLValidator — 3-stage validation pipeline."""

import pytest

from app.core.sql_validator import SQLValidator
from app.models.schema import ColumnSchema, SchemaSnapshot, TableSchema

# ── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def validator():
    return SQLValidator()


@pytest.fixture
def sample_schema():
    return SchemaSnapshot(
        database_type="postgresql",
        database_name="ecommerce",
        tables={
            "users": TableSchema(
                name="users",
                columns=[
                    ColumnSchema(name="id", type="INTEGER", is_primary_key=True),
                    ColumnSchema(name="name", type="VARCHAR(100)"),
                    ColumnSchema(name="email", type="VARCHAR(200)"),
                    ColumnSchema(name="created_at", type="TIMESTAMP"),
                ],
            ),
            "orders": TableSchema(
                name="orders",
                columns=[
                    ColumnSchema(name="id", type="INTEGER", is_primary_key=True),
                    ColumnSchema(name="user_id", type="INTEGER"),
                    ColumnSchema(name="amount", type="DECIMAL(10,2)"),
                    ColumnSchema(name="status", type="VARCHAR(20)"),
                    ColumnSchema(name="created_at", type="TIMESTAMP"),
                ],
            ),
        },
    )


# ═══════════════════════════════════════════════════════════════════════════
# Step 1 — Syntax check
# ═══════════════════════════════════════════════════════════════════════════


class TestSyntaxCheck:
    async def test_valid_select(self, validator):
        report = await validator.validate("SELECT * FROM orders")
        assert report.syntax_ok
        assert len(report.syntax_errors) == 0

    async def test_valid_select_with_where(self, validator):
        report = await validator.validate(
            "SELECT id, name FROM users WHERE email LIKE '%@example.com'"
        )
        assert report.syntax_ok

    async def test_valid_cte(self, validator):
        report = await validator.validate("""
            WITH active AS (SELECT * FROM users WHERE id > 0)
            SELECT * FROM active
        """)
        assert report.syntax_ok

    async def test_valid_join(self, validator):
        report = await validator.validate(
            "SELECT u.name, o.amount FROM users u "
            "INNER JOIN orders o ON u.id = o.user_id"
        )
        assert report.syntax_ok

    async def test_empty_sql(self, validator):
        report = await validator.validate("")
        assert not report.syntax_ok
        assert len(report.syntax_errors) >= 1

    async def test_whitespace_sql(self, validator):
        report = await validator.validate("   ")
        assert not report.syntax_ok

    async def test_garbage_input(self, validator):
        report = await validator.validate("NOT A VALID SQL STATEMENT !!!")
        assert not report.syntax_ok

    async def test_dialect_specific(self):
        v = SQLValidator(dialect="postgres")
        report = await v.validate("SELECT NOW()")
        assert report.syntax_ok


# ═══════════════════════════════════════════════════════════════════════════
# Step 2 — Schema reference check
# ═══════════════════════════════════════════════════════════════════════════


class TestSchemaRefCheck:
    async def test_all_tables_found(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT id, name FROM users", schema=sample_schema
        )
        assert report.schema_valid
        assert len(report.schema_errors) == 0

    async def test_table_not_found(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT * FROM nonexistent_table", schema=sample_schema
        )
        assert not report.schema_valid
        assert any("nonexistent_table" in e for e in report.schema_errors)

    async def test_column_not_found(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT nonexistent_col FROM users", schema=sample_schema
        )
        assert not report.schema_valid
        assert any("nonexistent_col" in e for e in report.schema_errors)

    async def test_qualified_column_found(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT users.id, orders.amount FROM users "
            "INNER JOIN orders ON users.id = orders.user_id",
            schema=sample_schema,
        )
        assert report.schema_valid

    async def test_qualified_column_wrong_table(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT users.nonexistent FROM users", schema=sample_schema
        )
        assert not report.schema_valid

    async def test_star_select_valid(self, validator, sample_schema):
        """SELECT * should not trigger column errors."""
        report = await validator.validate(
            "SELECT * FROM users", schema=sample_schema
        )
        assert report.schema_valid

    async def test_multiple_tables(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT u.name, o.amount FROM users u JOIN orders o ON u.id = o.user_id",
            schema=sample_schema,
        )
        assert report.schema_valid

    async def test_no_schema_skips(self, validator):
        """When no schema is provided, Step 2 is skipped."""
        report = await validator.validate("SELECT * FROM anything")
        assert report.schema_valid  # default is True


# ═══════════════════════════════════════════════════════════════════════════
# Step 3 — Type compatibility check
# ═══════════════════════════════════════════════════════════════════════════


class TestTypeCheck:
    async def test_compatible_types(self, validator, sample_schema):
        """INTEGER = INTEGER should be compatible."""
        report = await validator.validate(
            "SELECT * FROM users WHERE id = 1", schema=sample_schema
        )
        assert report.type_valid

    async def test_incompatible_types_warned(self, validator, sample_schema):
        """INTEGER = VARCHAR should trigger a type warning."""
        report = await validator.validate(
            "SELECT * FROM users WHERE id = 'some_string'", schema=sample_schema
        )
        # Type warnings are non-blocking
        assert report.type_valid  # type warnings don't invalidate
        # But they should appear in warnings
        assert any("TYPE_WARNING" in w for w in report.warnings)

    async def test_numeric_comparison_compatible(self, validator, sample_schema):
        """INTEGER vs DECIMAL should be compatible (both numeric)."""
        report = await validator.validate(
            "SELECT * FROM orders WHERE id = amount", schema=sample_schema
        )
        assert report.type_valid

    async def test_join_types_compatible(self, validator, sample_schema):
        """INTEGER user_id = INTEGER users.id should be compatible."""
        report = await validator.validate(
            "SELECT * FROM users u JOIN orders o ON u.id = o.user_id",
            schema=sample_schema,
        )
        assert report.type_valid

    async def test_no_schema_skips_type_check(self, validator):
        report = await validator.validate("SELECT * FROM t WHERE a = b")
        assert report.type_valid


# ═══════════════════════════════════════════════════════════════════════════
# Full pipeline & scoring
# ═══════════════════════════════════════════════════════════════════════════


class TestFullPipeline:
    async def test_all_pass_high_score(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT u.name, o.amount FROM users u "
            "INNER JOIN orders o ON u.id = o.user_id "
            "WHERE o.status = 'active'",
            schema=sample_schema,
        )
        assert report.passed
        assert report.score >= 0.9

    async def test_syntax_failure_zero_score(self, validator):
        report = await validator.validate("INVALID SQL !!!")
        assert not report.passed
        assert report.score == 0.0

    async def test_schema_failure_zero_score(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT * FROM ghosts", schema=sample_schema
        )
        assert not report.passed
        assert report.score == 0.0

    async def test_warnings_reduce_score(self, validator, sample_schema):
        """Type warnings should reduce the score but not fail."""
        report = await validator.validate(
            "SELECT * FROM users WHERE id = 'text_value'",
            schema=sample_schema,
        )
        assert report.passed  # syntax + schema OK
        assert report.score < 1.0  # warning penalty

    async def test_skip_syntax(self, validator):
        report = await validator.validate(
            "NOT VALID SQL", skip_syntax=True
        )
        assert not report.syntax_ok
        assert not report.passed
        assert any("READ_ONLY_ERROR" in error for error in report.syntax_errors)

    async def test_skip_schema(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT * FROM ghosts WHERE poltergeist = 1",
            schema=sample_schema,
            skip_schema=True,
        )
        assert report.schema_valid


# ═══════════════════════════════════════════════════════════════════════════
# ValidationReport fields
# ═══════════════════════════════════════════════════════════════════════════


class TestValidationReportFields:
    async def test_all_fields_present(self, validator, sample_schema):
        report = await validator.validate(
            "SELECT * FROM orders", schema=sample_schema
        )
        assert isinstance(report.passed, bool)
        assert isinstance(report.syntax_ok, bool)
        assert isinstance(report.schema_valid, bool)
        assert isinstance(report.type_valid, bool)
        assert isinstance(report.score, float)
        assert 0.0 <= report.score <= 1.0

    async def test_errors_as_lists(self, validator):
        report = await validator.validate("GARBAGE")
        assert isinstance(report.syntax_errors, list)
        assert isinstance(report.schema_errors, list)
        assert isinstance(report.type_errors, list)
        assert isinstance(report.warnings, list)


# ═══════════════════════════════════════════════════════════════════════════
# Type compatibility helper
# ═══════════════════════════════════════════════════════════════════════════


class TestTypeCompatibility:
    def test_int_int_compatible(self):
        assert SQLValidator._types_compatible("INTEGER", "INTEGER")

    def test_int_bigint_compatible(self):
        assert SQLValidator._types_compatible("INTEGER", "BIGINT")

    def test_int_decimal_compatible(self):
        assert SQLValidator._types_compatible("INTEGER", "DECIMAL(10,2)")

    def test_varchar_text_compatible(self):
        assert SQLValidator._types_compatible("VARCHAR(100)", "TEXT")

    def test_date_timestamp_compatible(self):
        assert SQLValidator._types_compatible("DATE", "TIMESTAMP")

    def test_int_varchar_incompatible(self):
        assert not SQLValidator._types_compatible("INTEGER", "VARCHAR(100)")

    def test_bool_int_incompatible(self):
        assert not SQLValidator._types_compatible("BOOLEAN", "INTEGER")

    def test_float_decimal_compatible(self):
        assert SQLValidator._types_compatible("FLOAT", "DECIMAL(10,2)")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SUM(o.amount) FROM orders o JOIN users u ON o.uid=u.id "
        "WHERE o.status='paid' AND u.status=1",
        "SELECT AVG(total) FROM (SELECT amount AS total FROM orders) a",
        "WITH q AS (SELECT status, amount FROM orders) SELECT AVG(q.amount) "
        "FROM q JOIN users u ON u.id=1 WHERE q.status='paid'",
        "SELECT SUM(DISTINCT amount) FROM orders WHERE amount BETWEEN 1 AND 100",
        "SELECT o.status FROM orders o WHERE EXISTS "
        "(SELECT 1 FROM users o WHERE o.status=2) AND o.status='paid'",
    ],
)
@pytest.mark.parametrize("dialect", ["sqlite", "postgres"])
async def test_numeric_precision_and_scoped_same_name_columns_do_not_warn(sql, dialect):
    from app.core.query_evidence import supplied_schema

    schema = supplied_schema(
        "CREATE TABLE orders(uid INT, status TEXT, amount DECIMAL(10,2));"
        "CREATE TABLE users(id INT, status INT, amount TEXT);",
        dialect,
    )
    report = await SQLValidator(dialect).validate(sql, schema=schema)
    assert report.passed, report.schema_errors
    assert report.type_valid and not report.type_errors


@pytest.mark.parametrize("dialect", ["sqlite", "postgres"])
async def test_mismatched_aggregate_and_comparison_are_still_reported(dialect):
    from app.core.query_evidence import supplied_schema

    schema = supplied_schema(
        "CREATE TABLE users(id INT, status INTEGER, amount TEXT);"
        "CREATE TABLE orders(uid INT, status TEXT, amount DECIMAL(10,2));",
        dialect,
    )
    report = await SQLValidator(dialect).validate(
        "SELECT SUM(u.amount) FROM users u JOIN orders o ON o.uid=u.id WHERE u.status='paid'",
        schema=schema,
    )
    assert report.passed and not report.type_valid
    assert any("TYPE_WARNING" in warning for warning in report.type_errors)
    assert any("TYPE_ERROR" in warning for warning in report.type_errors)


async def test_frozen_sql_references_pass_static_checks_and_match_fixture_facts():
    from app.core.query_evidence import supplied_schema
    from app.evaluation.acceptance_data import DIRECTORY
    from app.evaluation.acceptance_sql import load_sql, sql_self_check

    schema = supplied_schema((DIRECTORY / "schema.sql").read_text(encoding="utf-8"), "sqlite")
    suite = load_sql()
    validator = SQLValidator("sqlite")
    for case in suite["sql_cases"]:
        report = await validator.validate(case["gold_sql"], schema=schema)
        assert report.passed and report.type_valid, case["id"]
    checks = sql_self_check(suite)
    assert checks["gold_check_count"] == 90
    assert checks["counterexamples_killed"] == checks["counterexample_count"] == 30
