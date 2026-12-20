"""The workflow's DomainConfig can link terms without a vector index."""

from types import SimpleNamespace

import pytest

from app.knowledge.schema_retriever import SchemaRetriever
from app.models.domain import DomainConfig, GlossaryTerm, TermMapping
from app.models.schema import ColumnSchema, SchemaSnapshot, TableSchema


@pytest.fixture
def schema():
    tables = {
        f"discard_{i}": TableSchema(f"discard_{i}", columns=[ColumnSchema("id", "int")])
        for i in range(12)
    }
    tables["orders"] = TableSchema("orders", columns=[
        ColumnSchema("id", "int"), ColumnSchema("net", "int"), ColumnSchema("paid", "int"),
    ])
    return SchemaSnapshot("sqlite", "sales", tables)


@pytest.mark.parametrize("query", ["统计成交额趋势", "Show gross VOLUME", "show GMV by day"])
async def test_domain_config_fields_are_grounded_without_rag(schema, query):
    mapping = TermMapping("SUM(orders.net)", table="orders", condition="paid = 1")
    domain = DomainConfig("shop", glossary=[
        GlossaryTerm("成交额", "Gross volume", mapping=mapping),
        GlossaryTerm("GMV", mapping=mapping),
    ])
    result = await SchemaRetriever(None, glossary=domain).retrieve(query, schema)
    assert result.tables == ["orders"]
    assert {col.name for col in result.columns} == {"net", "paid"}
    assert not result.filtered_schema.tables["discard_0"].columns


async def test_unavailable_and_ambiguous_columns_are_ignored(schema):
    domain = DomainConfig("shop", glossary=[
        GlossaryTerm("GMV", mapping=TermMapping("SUM(net)", table="private")),
        GlossaryTerm("GMV", mapping=TermMapping("SUM(id)")),
        GlossaryTerm("GM", mapping=TermMapping("net")),
    ])
    result = await SchemaRetriever(None, glossary=domain).retrieve("GMV", schema)
    assert result.tables == result.columns == []


async def test_legacy_qualified_column_resolver(schema):
    glossary = SimpleNamespace(resolve=lambda term: ["orders.net", "fake.id", "id"])
    result = await SchemaRetriever(glossary=glossary).retrieve("revenue", schema)
    assert result.tables == ["orders"]
    assert [c.name for c in result.columns] == ["net"]
