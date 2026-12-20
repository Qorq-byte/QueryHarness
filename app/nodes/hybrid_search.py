r"""HybridSearchNode — wrap RAG hybrid search as a Harness Node.

See implementation-plan §4.8 and progress-log §3.7 for the full specification.

This node wraps the three RAG backends (SchemaMetadataRAG, MetricRAG,
DocumentStore) so they can be driven by ``WorkflowRunner`` via workflow YAML
plans.

The node supports four targeting modes via ``input.config["target"]``:

===========  =========================================================
Target        Behaviour
===========  =========================================================
``schema``    Find relevant tables/columns via ``SchemaMetadataRAG``.
``metrics``   Match business KPIs via ``MetricRAG``.
``documents`` Search platform docs via ``DocumentStore``.
``all``       Search all configured backends and merge results.
===========  =========================================================

Usage::

    node = HybridSearchNode(schema_rag=..., metric_rag=..., doc_store=...)
    output = await node.execute(NodeInput(
        query_text="monthly sales by region",
        config={"target": "schema", "top_k": 10, "db_id": "main"},
    ))
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.nodes.base import BaseNode, NodeInput, NodeOutput

# ── Result model ───────────────────────────────────────────────────────


@dataclass
class HybridSearchOutput:
    """Unified output from HybridSearchNode across all three RAG backends.

    Each field is a list of backend-specific result objects (or empty if the
    backend was not queried).
    """

    query: str = ""
    target: str = "all"

    # Schema results
    schema_results: list[Any] = field(default_factory=list)

    # Metric results
    metric_results: list[Any] = field(default_factory=list)

    # Document results
    document_results: list[Any] = field(default_factory=list)

    # Summary
    total_hits: int = 0
    errors: list[str] = field(default_factory=list)
    references: list[dict[str, str]] = field(default_factory=list)

    @property
    def best_table(self) -> str | None:
        """Return the most relevant table name from schema results, if any."""
        for result in self.schema_results:
            table_name = getattr(result, "table_name", None)
            if isinstance(table_name, str) and table_name:
                return table_name
        return None

    @property
    def best_metric(self) -> str | None:
        """Return the most relevant metric name, if any."""
        for result in self.metric_results:
            metric_name = getattr(result, "name", None)
            if isinstance(metric_name, str) and metric_name:
                return metric_name
        return None


# ── Node ───────────────────────────────────────────────────────────────


def _text(value: str | None, limit: int) -> str:
    return " ".join((value or "")[:limit].split())


def _reference_context(search: HybridSearchOutput) -> str:
    """Bound excerpts independently from public citation metadata.

    One excerpt per document prevents overlapping chunks from consuming
    all the space. Prefer one hit of each kind before adding more.
    """
    from itertools import zip_longest

    seen: set[tuple[str, str]] = set()
    records: list[str] = []
    remaining = 1500

    def add(kind: str, hit: Any, title: str, text: str = "") -> None:
        nonlocal remaining
        key = getattr(hit, "parent_doc_id", "") or hit.doc_id
        if not key or len(key) > 256 or (kind, key) in seen:
            return
        seen.add((kind, key))
        reference = {
            "type": kind, "id": key, "title": _text(title, 100),
            "domain": getattr(hit, "domain", "") or "",
            "db_id": getattr(hit, "db_id", "") or "",
        }
        record = json.dumps(
            {"type": kind, "id": key, "title": reference["title"], "text": _text(text, 200)},
            ensure_ascii=False, separators=(",", ":"),
        )
        if len(record) <= remaining:
            remaining -= len(record) + 1
            search.references.append(reference)
            records.append(record)

    for doc, metric, table in zip_longest(
        search.document_results[:3], search.metric_results[:3], search.schema_results[:3],
    ):
        if doc is not None:
            add("document", doc, doc.title, doc.content)
        if metric is not None:
            add("metric", metric, metric.name or metric.name_zh,
                f"{metric.description} {metric.formula}")
        if table is not None:
            name = ".".join(filter(None, (table.schema_name, table.table_name, table.column_name)))
            add("schema", table, name)
    return "\n".join(records)


class HybridSearchNode(BaseNode):
    """Execute hybrid search across one or more RAG backends.

    Wraps ``SchemaMetadataRAG``, ``MetricRAG``, and ``DocumentStore`` so
    they fit the Harness lifecycle (setup_input → execute → update_context).

    This node is **not** an ``AgenticNode`` — the RAG pipeline is deterministic
    (embedding + BM25 + RRF), with no LLM calls at retrieval time.

    Input config keys:
        ``target``: ``"schema"`` | ``"metrics"`` | ``"documents"`` | ``"all"``
        ``top_k``: int (default 10)
        ``db_id``: str — filter schema results to a database
        ``domain``: str — filter metric/doc results to a domain
        ``content_type``: str — filter doc results (faq, best_practice, etc.)
        ``language``: str — language hint (default ``"auto"``)

    Output context keys:
        ``hybrid_search_results`` — ``HybridSearchOutput``
    """

    name = "hybrid_search"
    description = (
        "Execute hybrid (dense + sparse) RAG search across schema metadata, "
        "business metrics, and platform documents via LanceDB + BM25 + RRF fusion"
    )

    def __init__(
        self,
        schema_rag: Any = None,
        metric_rag: Any = None,
        document_store: Any = None,
    ) -> None:
        """Create a HybridSearchNode with optional pre-configured RAG backends.

        Args:
            schema_rag: ``SchemaMetadataRAG`` instance (or ``None`` to disable).
            metric_rag: ``MetricRAG`` instance (or ``None`` to disable).
            document_store: ``DocumentStore`` instance (or ``None`` to disable).
        """
        super().__init__()
        self._schema_rag = schema_rag
        self._metric_rag = metric_rag
        self._doc_store = document_store

    # ── Properties ─────────────────────────────────────────────────────

    @property
    def has_schema(self) -> bool:
        return self._schema_rag is not None

    @property
    def has_metrics(self) -> bool:
        return self._metric_rag is not None

    @property
    def has_documents(self) -> bool:
        return self._doc_store is not None

    # ── Lifecycle ──────────────────────────────────────────────────────

    async def execute(self, input: NodeInput) -> NodeOutput:
        """Run hybrid search against the configured backend(s).

        Args:
            input: ``NodeInput`` whose ``query_text`` is the search query and
                   ``config`` controls the target backend(s) and filters.

        Returns:
            ``NodeOutput`` with ``HybridSearchOutput`` as ``result`` and in
            ``context["hybrid_search_results"]``.
        """
        query = input.query_text
        config = input.config

        if not query or not query.strip():
            return NodeOutput(
                result=HybridSearchOutput(errors=["Empty query"]),
                errors=["Empty query"],
                metadata={"status": "empty_query"},
            )

        target: str = config.get("target", "all")
        top_k: int = config.get("top_k", 10)
        db_id: str | None = config.get("db_id")
        scoped = bool(config.get("scoped"))
        domain: str | None = config.get("domain")
        content_type: str | None = config.get("content_type")
        language: str = config.get("language", "auto")

        output = HybridSearchOutput(query=query, target=target)
        errors: list[str] = []

        # ── Schema search ──────────────────────────────────────────
        if target in ("schema", "all") and self.has_schema and (db_id or not scoped):
            try:
                output.schema_results = await self._schema_rag.find_relevant_tables(
                    query, top_k=top_k, db_id=db_id, language=language,
                )
                if scoped:
                    schema = input.context.get("schema")
                    tables = schema.tables if schema else {}
                    output.schema_results = [
                        hit for hit in output.schema_results
                        if hit.db_id == db_id
                        and (table := tables.get(hit.table_name)) is not None
                        and (hit.schema_name or "") == (table.schema_name or "")
                        and (not hit.column_name or table.get_column(hit.column_name) is not None)
                    ][:top_k]
            except Exception:
                output.schema_results = []
                errors.append("Schema search failed")

        # ── Metric search ──────────────────────────────────────────
        if target in ("metrics", "all") and self.has_metrics:
            try:
                output.metric_results = await self._metric_rag.match_metrics(
                    query, top_k=top_k, domain=domain, language=language,
                )
                if scoped:
                    output.metric_results = [
                        hit for hit in output.metric_results if hit.domain == domain
                    ][:top_k]
            except Exception:
                output.metric_results = []
                errors.append("Metric search failed")

        # ── Document search ────────────────────────────────────────
        if target in ("documents", "all") and self.has_documents:
            try:
                # Existing uploads without an explicit domain use the empty string.
                # None means unrestricted search, so never pass it on the request path.
                scopes = (domain, "") if scoped and domain == "default" else (domain,)
                for scope in scopes:
                    hits = await self._doc_store.search(
                        query, top_k=top_k, content_type=content_type,
                        domain=scope, language=language,
                    )
                    output.document_results.extend(
                        hit for hit in hits if not scoped or hit.domain == scope
                    )
                if scoped:
                    output.document_results.sort(key=lambda hit: hit.rrf_score, reverse=True)
                    del output.document_results[top_k:]
            except Exception:
                output.document_results = []
                errors.append("Document search failed")

        rag_context = _reference_context(output) if scoped else ""
        output.errors = errors
        output.total_hits = (
            len(output.schema_results)
            + len(output.metric_results)
            + len(output.document_results)
        )

        if target not in ("schema", "metrics", "documents", "all"):
            return NodeOutput(
                result=output,
                errors=[f"Unknown target '{target}'"],
                metadata={"status": "unknown_target", "target": target},
            )

        return NodeOutput(
            result=output,
            metadata={
                "status": "success",
                "target": target,
                "total_hits": output.total_hits,
                "schema_hits": len(output.schema_results),
                "metric_hits": len(output.metric_results),
                "document_hits": len(output.document_results),
                "errors": errors,
            },
            context={"hybrid_search_results": output, "rag_context": rag_context or None},
        )

    async def update_context(
        self, output: NodeOutput, shared_context: dict[str, Any]
    ) -> dict[str, Any]:
        """Merge search results into the shared workflow context.

        In addition to ``hybrid_search_results``, convenience keys are
        set for the most common downstream consumers:
          - ``relevant_tables`` — list of table names (str)
          - ``relevant_metrics`` — list of metric names (str)
          - ``relevant_docs`` — list of document titles (str)
        """
        merged = {**shared_context}
        if output.context:
            merged.update(output.context)

        result: HybridSearchOutput | None = output.result
        if result is None:
            return merged

        # Convenience: extract top table names
        if result.schema_results:
            tables: list[str] = []
            seen: set[str] = set()
            for r in result.schema_results:
                tname = getattr(r, "table_name", None)
                if tname and tname not in seen:
                    seen.add(tname)
                    tables.append(tname)
            merged.setdefault("relevant_tables", tables)

        # Convenience: extract top metric names
        if result.metric_results:
            metrics: list[str] = []
            seen_m: set[str] = set()
            for r in result.metric_results:
                mname = getattr(r, "name", None)
                if mname and mname not in seen_m:
                    seen_m.add(mname)
                    metrics.append(mname)
            merged.setdefault("relevant_metrics", metrics)

        # Convenience: extract top document titles
        if result.document_results:
            docs: list[str] = []
            seen_d: set[str] = set()
            for r in result.document_results:
                dtitle = getattr(r, "title", None)
                if dtitle and dtitle not in seen_d:
                    seen_d.add(dtitle)
                    docs.append(dtitle)
            merged.setdefault("relevant_docs", docs)

        return merged
