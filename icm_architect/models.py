"""Data models for ICM (Interpreted Context Methodology) workspace plans."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

VALID_TIERS: tuple[str, ...] = ("system", "domain", "workflow", "task")

TIER_LABELS: dict[str, str] = {
    "system": "L0 System Charter",
    "domain": "L1 Domain Contracts",
    "workflow": "L2 Stage Workflows",
    "task": "L3 Task Context",
}


@dataclass
class ContextNode:
    """Represents a single scoped context document or artifact in an ICM workspace."""

    id: str
    title: str
    tier: str
    path: str
    summary: str
    estimated_tokens: int = 400
    required: bool = True
    tags: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContextNode:
        return cls(
            id=str(data["id"]),
            title=str(data["title"]),
            tier=str(data["tier"]),
            path=str(data["path"]),
            summary=str(data.get("summary", "")),
            estimated_tokens=int(data.get("estimated_tokens", 400)),
            required=bool(data.get("required", True)),
            tags=[str(tag) for tag in data.get("tags", [])],
        )


@dataclass
class WorkflowStage:
    """Represents an isolated execution stage with explicit context boundaries."""

    id: str
    name: str
    objective: str
    depends_on: list[str] = field(default_factory=list)
    context_refs: list[str] = field(default_factory=list)
    exclude_globs: list[str] = field(default_factory=list)
    entry_criteria: list[str] = field(default_factory=list)
    exit_artifacts: list[str] = field(default_factory=list)
    verification_cmd: str = ""
    token_budget: int = 8000

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowStage:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            objective=str(data.get("objective", "")),
            depends_on=[str(dep) for dep in data.get("depends_on", [])],
            context_refs=[str(ref) for ref in data.get("context_refs", [])],
            exclude_globs=[str(glob) for glob in data.get("exclude_globs", [])],
            entry_criteria=[str(item) for item in data.get("entry_criteria", [])],
            exit_artifacts=[str(item) for item in data.get("exit_artifacts", [])],
            verification_cmd=str(data.get("verification_cmd", "")),
            token_budget=int(data.get("token_budget", 8000)),
        )


@dataclass
class WorkspacePlan:
    """Complete ICM workspace specification prior to implementation."""

    name: str
    description: str
    architecture_style: str = "layered-icm"
    max_stage_tokens: int = 12000
    nodes: list[ContextNode] = field(default_factory=list)
    stages: list[WorkflowStage] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkspacePlan:
        return cls(
            name=str(data["name"]),
            description=str(data.get("description", "")),
            architecture_style=str(data.get("architecture_style", "layered-icm")),
            max_stage_tokens=int(data.get("max_stage_tokens", 12000)),
            nodes=[ContextNode.from_dict(item) for item in data.get("nodes", [])],
            stages=[WorkflowStage.from_dict(item) for item in data.get("stages", [])],
            metadata=dict(data.get("metadata", {})),
        )

    @classmethod
    def from_json(cls, raw: str) -> WorkspacePlan:
        return cls.from_dict(json.loads(raw))


@dataclass
class ValidationIssue:
    """Diagnostic issue produced during ICM workspace validation."""

    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    target_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StageMetrics:
    """Token and isolation metrics for a single workflow stage."""

    stage_id: str
    stage_name: str
    loaded_tokens: int
    token_budget: int
    utilization_pct: float
    context_refs_count: int
    has_verification: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HealthReport:
    """Aggregated validation and context-efficiency report for a WorkspacePlan."""

    valid: bool
    readiness_score: int
    total_nodes: int
    total_stages: int
    total_corpus_tokens: int
    avg_stage_tokens: float
    isolation_ratio: float
    execution_order: list[str]
    stage_metrics: list[StageMetrics]
    issues: list[ValidationIssue]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "readiness_score": self.readiness_score,
            "total_nodes": self.total_nodes,
            "total_stages": self.total_stages,
            "total_corpus_tokens": self.total_corpus_tokens,
            "avg_stage_tokens": self.avg_stage_tokens,
            "isolation_ratio": self.isolation_ratio,
            "execution_order": list(self.execution_order),
            "stage_metrics": [metric.to_dict() for metric in self.stage_metrics],
            "issues": [issue.to_dict() for issue in self.issues],
        }
