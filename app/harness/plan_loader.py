"""workflow.yml Plan template loader.

See SPEC §3.4.2 for the workflow Plan template specification.
"""

import re
import sys
from pathlib import Path
from typing import Any

import yaml

from app.models.workflow import (
    EvaluationConfig,
    FailurePolicy,
    NodeConfig,
    NodeDef,
    WorkflowPlan,
)


class PlanLoader:
    """Loads and caches workflow.yml Plan templates.

    Plans are stored as YAML files in app/workflow/plans/.
    Each file defines a DAG node_order that the WorkflowRunner follows.
    """

    def __init__(self, plans_dir: str = "app/workflow/plans"):
        self.plans_dir = Path(plans_dir)
        self._cache: dict[str, WorkflowPlan] = {}

    def load(self, plan_id: str) -> WorkflowPlan:
        """Load a plan template by ID.

        Caches in memory after first load. Use reload() to refresh.
        """
        if plan_id in self._cache:
            return self._cache[plan_id]

        path = self.path_for(plan_id)
        with path.open(encoding="utf-8") as f:
            try:
                raw = yaml.safe_load(f)
            except yaml.YAMLError as exc:
                raise ValueError("Invalid workflow YAML") from exc

        plan = self._parse(raw)
        if plan.id != plan_id:
            raise ValueError("Workflow plan id must match its file name")
        self._cache[plan_id] = plan
        return plan

    def reload(self, plan_id: str) -> WorkflowPlan:
        """Force-reload a plan (clears cache first)."""
        self._cache.pop(plan_id, None)
        return self.load(plan_id)

    def path_for(self, plan_id: str) -> Path:
        """Resolve an exact catalog entry even on case-insensitive filesystems."""
        if plan_id not in self.list_available():
            raise FileNotFoundError(f"Plan template not found: {plan_id}")
        return self.plans_dir / f"{plan_id}.yml"

    def list_available(self) -> list[str]:
        """List all available plan IDs."""
        if not self.plans_dir.exists():
            return []
        return sorted(
            p.stem for p in self.plans_dir.iterdir()
            if re.fullmatch(r"[a-zA-Z0-9_-]+\.yml", p.name)
            and not p.is_symlink() and p.is_file()
        )

    # ── Parser ──────────────────────────────────────────────────

    @staticmethod
    def _parse(raw: dict[str, Any]) -> WorkflowPlan:
        if not isinstance(raw, dict):
            raise ValueError("Workflow plan root must be a mapping")
        plan_data = raw.get("plan", raw)
        if not isinstance(plan_data, dict):
            raise ValueError("Workflow plan section must be a mapping")

        nodes = plan_data.get("node_order", [])
        if not isinstance(nodes, list):
            raise ValueError("Workflow node_order must be a list")
        node_order = []
        seen: set[str] = set()
        for nd in nodes:
            if not isinstance(nd, dict) or any(
                not isinstance(nd.get(field), str) or not nd[field].strip()
                for field in ("id", "node")
            ):
                raise ValueError("Workflow nodes require string id and node fields")
            dependencies = nd.get("depends_on", [])
            if (
                nd["id"] in seen or not isinstance(dependencies, list)
                or any(not isinstance(dep, str) or dep not in seen for dep in dependencies)
            ):
                raise ValueError("Invalid workflow dependency or duplicate node id")
            seen.add(nd["id"])
            node_order.append(
                NodeDef(
                    id=nd.get("id", ""),
                    node=nd.get("node", ""),
                    depends_on=dependencies,
                    on_failure=nd.get("on_failure", "abort"),
                    on_pass=nd.get("on_pass", ""),
                    on_fail=nd.get("on_fail", ""),
                    config=PlanLoader._parse_node_config(nd.get("config", {})),
                )
            )

        fp = plan_data.get("failure_policy", {})
        if not isinstance(fp, dict):
            raise ValueError("Workflow failure_policy must be a mapping")
        retries = fp.get("max_retries", 1)
        iterations = plan_data.get("max_iterations", 10)
        if type(retries) is not int or retries < 0 or type(iterations) is not int or iterations < 1:
            raise ValueError("Invalid workflow retry or iteration budget")
        failure_policy = FailurePolicy(
            max_retries=retries,
            on_exhausted=fp.get("on_exhausted", "abort"),
        )

        ev = plan_data.get("evaluation", {})
        if not isinstance(ev, dict) or type(ev.get("enabled", True)) is not bool:
            raise ValueError("Invalid workflow evaluation settings")
        metrics = ev.get("metrics", [])
        if not isinstance(metrics, list) or any(not isinstance(m, str) for m in metrics):
            raise ValueError("Workflow metrics must be a list of names")
        evaluation = EvaluationConfig(
            enabled=ev.get("enabled", True),
            metrics=metrics,
        )

        return WorkflowPlan(
            id=raw.get("id", ""),
            name=raw.get("name", ""),
            description=raw.get("description", ""),
            node_order=node_order,
            failure_policy=failure_policy,
            evaluation=evaluation,
            max_iterations=iterations,
            on_exhausted=plan_data.get("on_exhausted", "force_output"),
        )

    @staticmethod
    def _parse_node_config(raw: dict[str, Any] | None) -> NodeConfig:
        if raw is None:
            return NodeConfig()
        if not isinstance(raw, dict):
            raise ValueError("Workflow node config must be a mapping")
        for limit in ("max_rows", "timeout_ms"):
            if limit in raw and (type(raw[limit]) is not int or raw[limit] < 1):
                raise ValueError(f"Workflow node {limit} must be a positive integer")
        temperature = raw.get("temperature", 0.3)
        if type(temperature) not in (int, float) or not 0 <= temperature <= sys.float_info.max:
            raise ValueError("Workflow temperature must be a finite non-negative number")
        return NodeConfig(
            temperature=temperature,
            max_candidates=raw.get("max_candidates", 1),
            max_rows=raw.get("max_rows"),
            timeout_ms=raw.get("timeout_ms"),
            mode=raw.get("mode", "default"),
            extras={
                k: v
                for k, v in raw.items()
                if k
                not in {
                    "temperature",
                    "max_candidates",
                    "max_rows",
                    "timeout_ms",
                    "mode",
                }
            },
        )
