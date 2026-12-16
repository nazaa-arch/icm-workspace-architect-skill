"""ICM Workspace Architect — Context-first coding workflow planner and scaffold generator."""

from .models import (
    VALID_TIERS,
    ContextNode,
    HealthReport,
    StageMetrics,
    ValidationIssue,
    WorkflowStage,
    WorkspacePlan,
)
from .planner import (
    build_preset_plan,
    estimate_tokens,
    get_preset_names,
    topological_sort_stages,
    validate_and_analyze,
)
from .scaffold import (
    render_mermaid_graph,
    render_root_context,
    render_skill_markdown,
    render_stage_playbook,
    scaffold_workspace,
)

__all__ = [
    "VALID_TIERS",
    "ContextNode",
    "HealthReport",
    "StageMetrics",
    "ValidationIssue",
    "WorkflowStage",
    "WorkspacePlan",
    "build_preset_plan",
    "estimate_tokens",
    "get_preset_names",
    "topological_sort_stages",
    "validate_and_analyze",
    "render_mermaid_graph",
    "render_root_context",
    "render_skill_markdown",
    "render_stage_playbook",
    "scaffold_workspace",
]

__version__ = "0.1.0"
