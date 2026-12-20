"""Regression tests for the default tenant's YAML catalog and its mirrors."""

import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api import domains
from app.workflow.query_domain import resolve_query_domain


@pytest.fixture
async def domain(request):
    name = "test_update_" + request.node.name[:38].replace("[", "_").replace("]", "_")
    assert domains.DOMAINS_DIR.resolve() != Path("app/config/domains").resolve()
    await domains.create_domain(domains.DomainCreateRequest(name=name, keywords=["retail"]))
    return name


@pytest.mark.parametrize("kind", ["term", "rule"])
async def test_rename_conflict(domain, kind):
    if kind == "term":
        add, update, read = (
            domains.add_glossary_term, domains.update_glossary_term, domains.list_glossary,
        )

        def item(key):
            return domains.TermAddRequest(term=key, description=key)
    else:
        add, update, read = domains.add_rule, domains.update_rule, domains.list_rules

        def item(key):
            return domains.RuleAddRequest(id=key, description=key)

    for key in ("old", "taken"):
        await add(domain, item(key))
    original = await read(domain)
    source = domains.DOMAINS_DIR / f"{domain}.yml"
    before = source.read_bytes()
    with pytest.raises(HTTPException) as caught:
        await update(domain, "old", item("taken"))
    assert caught.value.status_code == 409
    assert await read(domain) == original
    assert source.read_bytes() == before


async def test_mutations_visible_to_query_and_reload(domain):
    item = domains.TermAddRequest(
        term="volume", expression="orders.total", table="orders",
        condition="total > 0", precision=0, tags=["important"],
    )
    await domains.add_glossary_term(domain, item)
    await domains.add_rule(domain, domains.RuleAddRequest(id="strict", pattern="volume"))
    current = await resolve_query_domain(domain)
    assert current.glossary[0].mapping.precision == 0
    assert current.rules[0].domain_id == domain
    listing = await domains.list_glossary(domain)
    assert listing["terms"][0]["mapping"]["condition"] == "total > 0"
    actual = await domains.detect_domain(domains.DetectRequest(query_text="retail volume"))
    assert any(m["domain"] == domain and m["matched_terms"] for m in actual["matches"])
    domains._domain_manager.reload()
    assert await resolve_query_domain(domain) == current
    await domains.delete_glossary_term(domain, "volume")
    await domains.delete_rule(domain, "strict")
    changed = await resolve_query_domain(domain)
    assert changed.glossary == changed.rules == []


async def test_persistence_error_keeps_memory_and_file(domain, monkeypatch):
    source = domains.DOMAINS_DIR / f"{domain}.yml"
    original = source.read_bytes()

    def unavailable(*args, **kwargs):
        raise OSError("private path")

    with monkeypatch.context() as patch:
        patch.setattr("os.replace", unavailable)
        with pytest.raises(HTTPException) as caught:
            await domains.add_glossary_term(domain, domains.TermAddRequest(term="pending"))
        assert caught.value.status_code == 500
        assert "private path" not in str(caught.value.detail)
    assert (await domains.list_glossary(domain))["terms"] == []
    assert source.read_bytes() == original


async def test_unreadable_existing_file_is_not_replaced():
    name = "test_update_invalid_source"
    source = domains.DOMAINS_DIR / f"{name}.yml"
    assert source.parent.resolve() != Path("app/config/domains").resolve()
    text = "name: [incomplete"
    source.write_text(text, encoding="utf-8")
    try:
        with pytest.raises(HTTPException) as caught:
            await domains.create_domain(domains.DomainCreateRequest(name=name))
        assert caught.value.status_code == 409
        assert source.read_text(encoding="utf-8") == text
    finally:
        source.unlink()


async def test_concurrent_inserts_do_not_overwrite(domain):
    result = await asyncio.gather(*(
        domains.add_glossary_term(domain, domains.TermAddRequest(term="busy", description=label))
        for label in ["one", "two"]
    ), return_exceptions=True)
    assert len([r for r in result if isinstance(r, HTTPException) and r.status_code == 409]) == 1
    assert (await domains.list_glossary(domain))["total"] == 1
