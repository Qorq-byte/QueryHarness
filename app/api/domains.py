"""Domain CRUD. The default tenant uses committed YAML snapshots, others use MySQL."""

from __future__ import annotations

import os
import re
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api import tenant_domains
from app.db.runtime import temporary_gate
from app.knowledge.domain_manager import DomainManager
from app.models.domain import DomainConfig
from app.storage.domain_catalog import (
    DomainCatalogNotFoundError,
    DomainItemKind,
    TenantDomainCatalog,
)
from app.storage.mysql_store import MySQLStore, get_store

router = APIRouter()
DOMAINS_DIR = Path("app/config/domains")
_domain_manager = DomainManager(str(DOMAINS_DIR), auto_load=True)


def _validate_domain_name(domain_id: str) -> None:
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", domain_id):
        raise HTTPException(status_code=422, detail="Invalid domain identifier")


def _safe_domain_path(domain_id: str) -> Path:
    _validate_domain_name(domain_id)
    target = DOMAINS_DIR / f"{domain_id}.yml"
    if target.is_symlink() or target.resolve().parent != DOMAINS_DIR.resolve():
        raise HTTPException(status_code=422, detail="Invalid domain path")
    return target


def _current(domain_id: str) -> DomainConfig:
    domain = _domain_manager.get(domain_id)
    if domain is None:
        raise HTTPException(status_code=404, detail=f"Domain '{domain_id}' not found")
    return domain


def _read_domain(domain_id: str) -> dict[str, Any]:
    """Work on a private copy, retaining extensions unknown to this API."""
    _current(domain_id)
    path = _safe_domain_path(domain_id)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise HTTPException(status_code=500, detail="Cannot read domain configuration") from exc
    if not isinstance(data, dict) or data.get("name") != domain_id:
        raise HTTPException(status_code=409, detail="Domain configuration does not match")
    return data


def _commit(data: dict[str, Any], *, create: bool = False) -> DomainConfig:
    """Publish only after a validated, complete file has been committed."""
    path = _safe_domain_path(data["name"])
    temporary: Path | None = None
    try:
        domain = DomainManager.from_mapping(data)
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
            temporary = Path(out.name)
            yaml.safe_dump(data, out, allow_unicode=True, sort_keys=False)
            out.flush()
            os.fsync(out.fileno())
        if create:
            # Never replace an unparsed or concurrently created file.
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
            temporary = None
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail="Domain already exists") from exc
    except (OSError, ValueError, TypeError, AttributeError, yaml.YAMLError) as exc:
        raise HTTPException(status_code=500, detail="Cannot save domain configuration") from exc
    finally:
        if temporary is not None:
            with suppress(OSError):
                temporary.unlink()
    _domain_manager.publish(domain)
    return domain


def _get_store() -> MySQLStore | None:
    return get_store()


async def _mirror(
    domain: DomainConfig,
    result: dict[str, Any],
    kind: DomainItemKind | None = None,
    fields: dict[str, Any] | None = None,
    previous: str | None = None,
) -> None:
    """Keep optional MySQL data in sync without masking a committed YAML write."""
    store = _get_store()
    result["persistence"] = "yaml"
    result["warnings"] = []
    if store is None:
        return
    try:
        if kind is None and result["status"] == "deleted":
            await store.delete_domain(domain.name)
        else:
            if kind is None or await store.get_domain(domain.name) is None:
                await store.save_domain({
                    "name": domain.name,
                    "label_zh": domain.label.get("zh", ""),
                    "label_en": domain.label.get("en", ""),
                    "description_zh": domain.description.get("zh", ""),
                    "description_en": domain.description.get("en", ""),
                    "keywords": domain.keywords,
                    "databases": domain.databases,
                    "timezone": domain.timezone,
                    "currency": domain.currency,
                    "is_active": _domain_manager.active_name == domain.name,
                }, create_only=kind is not None or result["status"] == "created")
            if kind is not None:
                catalog = TenantDomainCatalog(store)
                try:
                    await catalog.write_item(domain.name, kind, fields, current_key=previous)
                except DomainCatalogNotFoundError:
                    # Built-in domains can predate their SQL mirror.
                    if fields is not None:
                        await catalog.write_item(domain.name, kind, fields)
        result["persistence"] = "yaml+mysql"
    except Exception:
        result["warnings"].append("Domain saved locally. MySQL mirror update failed.")


async def _sync_metrics(
    domain: DomainConfig,
    result: dict[str, Any],
    kind: DomainItemKind | None = None,
    previous: str | None = None,
    index: int | None = None,
) -> None:
    from app.rag import get_metric_rag
    from app.rag.converters import business_rule_to_metric_doc, glossary_term_to_metric_doc

    try:
        rag = get_metric_rag()
        if kind is None:
            rag.delete_domain_metrics(domain.name)
        else:
            prefix = "glossary" if kind == "term" else "rule"
            old_id = f"{prefix}.{domain.name}.{previous}" if previous is not None else None
            if index is not None:
                doc = (
                    glossary_term_to_metric_doc(domain.glossary[index], domain.name)
                    if kind == "term"
                    else business_rule_to_metric_doc(domain.rules[index], domain.name)
                )
                await rag.index_metrics([doc], replace_id=old_id)
            elif old_id is not None:
                rag.delete_metric(old_id)
        result["rag_indexed"] = True
    except Exception:
        result["rag_indexed"] = False
        result["warnings"].append("Domain saved. Search index refresh required.")


class DomainCreateRequest(BaseModel):
    """Request body for POST /api/v1/domains — create a new domain."""

    name: str = Field(..., description="Domain identifier (e.g., 'healthcare')", min_length=1)
    label_zh: str = Field(default="", description="Chinese label")
    label_en: str = Field(default="", description="English label")
    description_zh: str = Field(default="", description="Chinese description")
    description_en: str = Field(default="", description="English description")
    databases: list[dict[str, Any]] = Field(default_factory=list, description="Database configs")
    keywords: list[str] = Field(default_factory=list, description="Domain keywords (zh + en)")
    timezone: str = Field(default="UTC")
    currency: str = Field(default="USD")


class DomainUpdateRequest(BaseModel):
    """Request body for PUT /api/v1/domains/{id} — update a domain."""

    label_zh: str | None = None
    label_en: str | None = None
    description_zh: str | None = None
    description_en: str | None = None
    databases: list[dict[str, Any]] | None = None
    keywords: list[str] | None = None
    timezone: str | None = None
    currency: str | None = None


class TermAddRequest(BaseModel):
    """Request body for POST /api/v1/domains/{id}/glossary — add a term."""

    term: str = Field(..., min_length=1, description="Business term name (zh)")
    term_en: str = Field(default="", description="English term name")
    description: str = Field(default="", description="Term description")
    expression: str = Field(default="", description="SQL expression")
    mapping_type: Literal["derived_column", "filter_condition", "table_ref"] = Field(
        default="derived_column",
        description="Mapping type: derived_column, filter_condition, or table_ref",
    )
    table: str | None = None
    condition: str | None = None
    precision: int | None = None
    tags: list[str] = Field(default_factory=list)


class RuleAddRequest(BaseModel):
    """Request body for POST /api/v1/domains/{id}/rules — add a rule."""

    id: str = Field(..., min_length=1, description="Unique rule identifier")
    description: str = Field(default="", description="Rule description")
    pattern: str = Field(default="", description="Regex pattern for matching")
    enforce: list[str] = Field(default_factory=list, description="Enforcement directives")
    sql_template: str = Field(default="", description="SQL template for the rule")


class DetectRequest(BaseModel):
    """Request body for POST /api/v1/domains/detect — auto-detect domain."""

    query_text: str = Field(..., min_length=1, description="NL query text to classify")


# ── GET /domains — list all available domains ────────────────────────────


@router.get("/domains")
async def list_domains() -> dict[str, Any]:
    """List all available domains with their configurations."""
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.list_domains()
    domains: list[dict[str, Any]] = []
    for name in sorted(_domain_manager.list_all()):
        cfg = _domain_manager.get(name)
        if cfg is None:
            continue
        domains.append(
            {
                "name": cfg.name,
                "label": cfg.label,
                "description": cfg.description,
                "keywords": cfg.keywords,
                "databases": cfg.databases,
                "timezone": cfg.timezone,
                "currency": cfg.currency,
                "glossary_count": len(cfg.glossary),
                "rules_count": len(cfg.rules),
                "is_active": _domain_manager.active_name == name,
            }
        )

    return {
        "domains": domains,
        "active": _domain_manager.active_name,
        "total": len(domains),
    }


@router.post("/domains", status_code=201)
async def create_domain(req: DomainCreateRequest) -> dict[str, Any]:
    name = req.name.strip()
    _validate_domain_name(name)
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.create_domain(name, req.model_dump())
    async with temporary_gate(("domain-write", name.casefold())):
        if any(name.casefold() == old.casefold() for old in _domain_manager.list_all()):
            raise HTTPException(status_code=409, detail=f"Domain '{name}' already exists")
        domain = _commit({
            "name": name,
            "label": {"zh": req.label_zh or name, "en": req.label_en or name},
            "description": {"zh": req.description_zh, "en": req.description_en},
            "databases": req.databases,
            "keywords": req.keywords,
            "timezone": req.timezone,
            "currency": req.currency,
            "glossary": [],
            "rules": [],
        }, create=True)
        result = {"status": "created", "name": name, "path": f"{name}.yml"}
        await _mirror(domain, result)
        return result


@router.put("/domains/{domain_id}")
async def update_domain(domain_id: str, req: DomainUpdateRequest) -> dict[str, Any]:
    domain_id = domain_id.strip()
    changes = req.model_dump(exclude_none=True)
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.update_domain(domain_id, changes)
    async with temporary_gate(("domain-write", domain_id.casefold())):
        data = _read_domain(domain_id)
        for field, value in changes.items():
            if field.startswith(("label_", "description_")):
                key, lang = field.split("_")
                data.setdefault(key, {})[lang] = value
            else:
                data[field] = value
        domain = _commit(data)
        result = {
            "status": "updated", "name": domain.name,
            "label": domain.label, "keywords": domain.keywords,
        }
        await _mirror(domain, result)
        return result


@router.delete("/domains/{domain_id}")
async def delete_domain(domain_id: str) -> dict[str, Any]:
    domain_id = domain_id.strip()
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.delete_domain(domain_id)
    async with temporary_gate(("domain-write", domain_id.casefold())):
        domain = _current(domain_id)
        _read_domain(domain_id)
        try:
            _safe_domain_path(domain_id).unlink()
        except OSError as exc:
            raise HTTPException(status_code=500, detail="Cannot remove domain") from exc
        _domain_manager.remove(domain_id)
        result = {"status": "deleted", "domain": domain_id}
        await _mirror(domain, result)
        await _sync_metrics(domain, result)
        return result


def _term_data(req: TermAddRequest) -> dict[str, Any]:
    data = req.model_dump(include={"term", "term_en", "description", "tags"})
    if req.expression or req.table or req.condition or req.precision is not None:
        data["mapping"] = {
            "type": req.mapping_type,
            **req.model_dump(include={"expression", "table", "condition", "precision"},
                             exclude_none=True),
        }
    return data


async def _write_item(
    domain_id: str, kind: DomainItemKind,
    req: TermAddRequest | RuleAddRequest | None, previous: str | None = None,
) -> dict[str, Any]:
    domain_id = domain_id.strip()
    previous = previous.strip() if previous is not None else None
    section, key = ("glossary", "term") if kind == "term" else ("rules", "id")
    fields = req.model_dump() if req else None
    identifier = fields[key].strip() if fields else previous
    if not identifier:
        raise HTTPException(status_code=422, detail="Item identifier required")
    if fields:
        fields[key] = identifier
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.write_item(domain_id, kind, fields, current_key=previous)

    async with temporary_gate(("domain-write", domain_id.casefold())):
        data = _read_domain(domain_id)
        items = data.get(section) or []
        data[section] = items
        if not isinstance(items, list) or any(
            not isinstance(item, dict) or not isinstance(item.get(key), str) for item in items
        ):
            raise HTTPException(status_code=409, detail="Invalid domain item identifiers")
        matches = [i for i, item in enumerate(items) if item[key] == previous]
        if previous is not None and not matches:
            raise HTTPException(status_code=404, detail=f"{kind.capitalize()} not found")
        position = matches[0] if matches else len(items)
        if len(matches) > 1 or any(
            i != position and str(item.get(key, "")).casefold() == identifier.casefold()
            for i, item in enumerate(items)
        ):
            raise HTTPException(status_code=409, detail=f"{kind.capitalize()} already exists")

        if req is None:
            del items[position]
            status = "deleted"
        else:
            entry = _term_data(req) if isinstance(req, TermAddRequest) else req.model_dump()
            entry[key] = identifier
            if previous is None:
                items.append(entry)
                status = "created"
            else:
                # Retain application-specific metadata on existing items.
                extras = {k: v for k, v in items[position].items() if k != "mapping"}
                items[position] = {**extras, **entry}
                status = "updated"
        domain = _commit(data)
        result = {
            "status": status, "domain": domain_id,
            "term" if kind == "term" else "rule_id": identifier,
        }
        await _mirror(domain, result, kind, fields, previous)
        await _sync_metrics(domain, result, kind, previous, position if req else None)
        return result


@router.get("/domains/{domain_id}/glossary")
async def list_glossary(domain_id: str) -> dict[str, Any]:
    domain_id = domain_id.strip()
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.list_items(domain_id, "term")
    terms = [asdict(term) for term in _current(domain_id).glossary]
    return {"domain": domain_id, "terms": terms, "total": len(terms)}


@router.get("/domains/{domain_id}/rules")
async def list_rules(domain_id: str) -> dict[str, Any]:
    domain_id = domain_id.strip()
    if tenant_domains.uses_mysql_catalog():
        return await tenant_domains.list_items(domain_id, "rule")
    rules = [
        {k: v for k, v in asdict(rule).items() if k != "domain_id"}
        for rule in _current(domain_id).rules
    ]
    return {"domain": domain_id, "rules": rules, "total": len(rules)}


@router.post("/domains/{domain_id}/glossary", status_code=201)
async def add_glossary_term(domain_id: str, req: TermAddRequest) -> dict[str, Any]:
    return await _write_item(domain_id, "term", req)


@router.put("/domains/{domain_id}/glossary/{term}")
async def update_glossary_term(domain_id: str, term: str, req: TermAddRequest) -> dict[str, Any]:
    return await _write_item(domain_id, "term", req, term)


@router.delete("/domains/{domain_id}/glossary/{term}")
async def delete_glossary_term(domain_id: str, term: str) -> dict[str, Any]:
    return await _write_item(domain_id, "term", None, term)


@router.post("/domains/{domain_id}/rules", status_code=201)
async def add_rule(domain_id: str, req: RuleAddRequest) -> dict[str, Any]:
    return await _write_item(domain_id, "rule", req)


@router.put("/domains/{domain_id}/rules/{rule_id}")
async def update_rule(domain_id: str, rule_id: str, req: RuleAddRequest) -> dict[str, Any]:
    return await _write_item(domain_id, "rule", req, rule_id)


@router.delete("/domains/{domain_id}/rules/{rule_id}")
async def delete_rule(domain_id: str, rule_id: str) -> dict[str, Any]:
    return await _write_item(domain_id, "rule", None, rule_id)


@router.post("/domains/detect")
async def detect_domain(req: DetectRequest) -> dict[str, Any]:
    """Auto-detect the best domain for a given NL query.

    Uses the 3-layer detection strategy (keywords → terms → schema)
    and returns the best match if confidence >= 0.6.
    """
    matches = (
        await tenant_domains.detect_domains(req.query_text)
        if tenant_domains.uses_mysql_catalog() else _domain_manager.detect(req.query_text)
    )
    best = matches[0] if matches and matches[0].score >= 0.6 else None

    return {
        "query_text": req.query_text,
        "matches": [
            {
                "domain": m.domain.name,
                "score": round(m.score, 4),
                "matched_keywords": m.matched_keywords,
                "matched_terms": m.matched_terms,
            }
            for m in matches
        ],
        "best": {
            "domain": best.domain.name,
            "score": round(best.score, 4),
            "matched_keywords": best.matched_keywords,
            "matched_terms": best.matched_terms,
        }
        if best
        else None,
        "recommendation": best.domain.name if best and best.score >= 0.6 else None,
    }
