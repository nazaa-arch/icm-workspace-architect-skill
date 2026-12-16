"""Planning presets, dependency graph sorting, and context-rot validation."""

from __future__ import annotations

from collections import deque

from .models import (
    VALID_TIERS,
    ContextNode,
    HealthReport,
    StageMetrics,
    ValidationIssue,
    WorkflowStage,
    WorkspacePlan,
)


def estimate_tokens(text: str) -> int:
    """Estimate LLM token count deterministically from raw text using stdlib only."""
    stripped = text.strip()
    if not stripped:
        return 0
    char_estimate = len(stripped) / 4.0
    word_estimate = len(stripped.split()) * 1.3
    return max(1, round((char_estimate + word_estimate) / 2.0))


def get_preset_names() -> list[str]:
    """Return available built-in ICM workspace preset identifiers."""
    return ["nextjs-fullstack", "python-cli", "agent-skill"]


def build_preset_plan(preset: str, project_name: str | None = None) -> WorkspacePlan:
    """Create a curated WorkspacePlan for a given architecture preset."""
    builders = {
        "nextjs-fullstack": _build_nextjs_fullstack_plan,
        "python-cli": _build_python_cli_plan,
        "agent-skill": _build_agent_skill_plan,
    }
    if preset not in builders:
        available = ", ".join(get_preset_names())
        raise ValueError(f"Unknown preset '{preset}'. Available presets: {available}")
    return builders[preset](project_name)


def topological_sort_stages(stages: list[WorkflowStage]) -> tuple[list[str], list[list[str]]]:
    """Sort workflow stages topologically and detect dependency cycles.

    Returns (execution_order, cycles). Unknown dependencies are ignored here so
    validation can report them separately without crashing graph traversal.
    """
    stage_ids = [stage.id for stage in stages]
    stage_set = set(stage_ids)
    in_degree: dict[str, int] = {sid: 0 for sid in stage_ids}
    dependents: dict[str, list[str]] = {sid: [] for sid in stage_ids}

    for stage in stages:
        seen_deps: set[str] = set()
        for dep in stage.depends_on:
            if dep in stage_set and dep not in seen_deps:
                seen_deps.add(dep)
                dependents[dep].append(stage.id)
                in_degree[stage.id] += 1

    queue: deque[str] = deque(sid for sid in stage_ids if in_degree[sid] == 0)
    order: list[str] = []

    while queue:
        current = queue.popleft()
        order.append(current)
        for nxt in dependents[current]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(order) == len(stage_ids):
        return order, []

    unresolved = {sid for sid in stage_ids if sid not in set(order)}
    cycles = _extract_cycles(stages, unresolved)
    return [], cycles


def _extract_cycles(stages: list[WorkflowStage], unresolved: set[str]) -> list[list[str]]:
    adj: dict[str, list[str]] = {
        stage.id: [dep for dep in stage.depends_on if dep in unresolved]
        for stage in stages
        if stage.id in unresolved
    }
    cycles: list[list[str]] = []
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in adj.get(node, []):
            nxt_state = state.get(nxt, 0)
            if nxt_state == 0:
                dfs(nxt)
            elif nxt_state == 1:
                idx = stack.index(nxt)
                cycle = stack[idx:] + [nxt]
                if cycle not in cycles:
                    cycles.append(cycle)
        stack.pop()
        state[node] = 2

    for sid in sorted(unresolved):
        if state.get(sid, 0) == 0:
            dfs(sid)
    return cycles


def validate_and_analyze(plan: WorkspacePlan) -> HealthReport:
    """Validate an ICM WorkspacePlan and compute context isolation & readiness metrics."""
    issues: list[ValidationIssue] = []

    if not plan.name.strip():
        issues.append(
            ValidationIssue(
                severity="error",
                code="ERR_EMPTY_PLAN_NAME",
                message="Workspace plan name must not be empty.",
            )
        )

    if not plan.nodes or not plan.stages:
        issues.append(
            ValidationIssue(
                severity="error",
                code="ERR_EMPTY_PLAN",
                message="Workspace plan must define at least one context node and one workflow stage.",
            )
        )

    node_map: dict[str, ContextNode] = {}
    for node in plan.nodes:
        if node.id in node_map:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="ERR_DUPLICATE_NODE_ID",
                    message=f"Duplicate context node ID '{node.id}'.",
                    target_id=node.id,
                )
            )
        else:
            node_map[node.id] = node

        if node.tier not in VALID_TIERS:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="ERR_INVALID_TIER",
                    message=f"Context node '{node.id}' has invalid tier '{node.tier}'. Expected one of {VALID_TIERS}.",
                    target_id=node.id,
                )
            )

        if node.estimated_tokens <= 0:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="WARN_ZERO_TOKEN_NODE",
                    message=f"Context node '{node.id}' has non-positive token estimate ({node.estimated_tokens}).",
                    target_id=node.id,
                )
            )

    stage_map: dict[str, WorkflowStage] = {}
    referenced_nodes: set[str] = set()

    for stage in plan.stages:
        if stage.id in stage_map:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="ERR_DUPLICATE_STAGE_ID",
                    message=f"Duplicate workflow stage ID '{stage.id}'.",
                    target_id=stage.id,
                )
            )
        else:
            stage_map[stage.id] = stage

        if stage.token_budget <= 0:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="ERR_INVALID_STAGE_BUDGET",
                    message=f"Stage '{stage.id}' must have a positive token_budget.",
                    target_id=stage.id,
                )
            )

    for stage in plan.stages:
        for dep in stage.depends_on:
            if dep not in stage_map:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="ERR_UNKNOWN_DEPENDENCY",
                        message=f"Stage '{stage.id}' depends on unknown stage '{dep}'.",
                        target_id=stage.id,
                    )
                )
            elif dep == stage.id:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="ERR_SELF_DEPENDENCY",
                        message=f"Stage '{stage.id}' cannot depend on itself.",
                        target_id=stage.id,
                    )
                )

        seen_refs: set[str] = set()
        for ref in stage.context_refs:
            if ref in seen_refs:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="WARN_DUPLICATE_CONTEXT_REF",
                        message=f"Stage '{stage.id}' references context node '{ref}' multiple times.",
                        target_id=stage.id,
                    )
                )
            seen_refs.add(ref)
            if ref not in node_map:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="ERR_UNKNOWN_CONTEXT_REF",
                        message=f"Stage '{stage.id}' references unknown context node '{ref}'.",
                        target_id=stage.id,
                    )
                )
            else:
                referenced_nodes.add(ref)

    execution_order, cycles = topological_sort_stages(plan.stages)
    for cycle in cycles:
        issues.append(
            ValidationIssue(
                severity="error",
                code="ERR_DEPENDENCY_CYCLE",
                message=f"Circular stage dependency detected: {' -> '.join(cycle)}.",
                target_id=cycle[0],
            )
        )

    for node in plan.nodes:
        if node.id not in referenced_nodes:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="WARN_ORPHAN_NODE",
                    message=f"Context node '{node.id}' is not referenced by any workflow stage.",
                    target_id=node.id,
                )
            )

    stage_metrics: list[StageMetrics] = []
    total_corpus_tokens = sum(max(0, node.estimated_tokens) for node in plan.nodes)
    total_loaded_across_stages = 0

    for stage in plan.stages:
        unique_refs = list(dict.fromkeys(stage.context_refs))
        loaded_tokens = sum(
            max(0, node_map[ref].estimated_tokens) for ref in unique_refs if ref in node_map
        )
        total_loaded_across_stages += loaded_tokens
        utilization = round((loaded_tokens / stage.token_budget) * 100.0, 1) if stage.token_budget > 0 else 0.0

        stage_metrics.append(
            StageMetrics(
                stage_id=stage.id,
                stage_name=stage.name,
                loaded_tokens=loaded_tokens,
                token_budget=stage.token_budget,
                utilization_pct=utilization,
                context_refs_count=len(unique_refs),
                has_verification=bool(stage.verification_cmd.strip()),
            )
        )

        if stage.token_budget > 0 and loaded_tokens > stage.token_budget:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="ERR_STAGE_BUDGET_EXCEEDED",
                    message=(
                        f"Stage '{stage.id}' loads {loaded_tokens} tokens, exceeding its budget "
                        f"of {stage.token_budget} tokens."
                    ),
                    target_id=stage.id,
                )
            )
        elif stage.token_budget > 0 and utilization >= 85.0:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="WARN_HIGH_STAGE_UTILIZATION",
                    message=(
                        f"Stage '{stage.id}' uses {utilization}% of its token budget "
                        f"({loaded_tokens}/{stage.token_budget})."
                    ),
                    target_id=stage.id,
                )
            )

        if loaded_tokens > plan.max_stage_tokens:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="WARN_EXCEEDS_WORKSPACE_CAP",
                    message=(
                        f"Stage '{stage.id}' loads {loaded_tokens} tokens, above workspace "
                        f"cap of {plan.max_stage_tokens}."
                    ),
                    target_id=stage.id,
                )
            )

        if not stage.exit_artifacts:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="WARN_MISSING_EXIT_ARTIFACTS",
                    message=f"Stage '{stage.id}' defines no exit_artifacts.",
                    target_id=stage.id,
                )
            )

        if not stage.verification_cmd.strip():
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="WARN_MISSING_VERIFICATION",
                    message=f"Stage '{stage.id}' defines no verification_cmd.",
                    target_id=stage.id,
                )
            )

        if len(plan.stages) > 1 and len(plan.nodes) >= 3:
            coverage = len(unique_refs) / len(plan.nodes)
            if coverage >= 0.85:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="WARN_LOW_ISOLATION",
                        message=(
                            f"Stage '{stage.id}' loads {len(unique_refs)}/{len(plan.nodes)} context nodes "
                            f"({round(coverage * 100)}%), risking context rot."
                        ),
                        target_id=stage.id,
                    )
                )

    avg_stage_tokens = (
        round(total_loaded_across_stages / len(plan.stages), 1) if plan.stages else 0.0
    )
    if total_corpus_tokens > 0 and plan.stages:
        isolation_ratio = round(max(0.0, 1.0 - (avg_stage_tokens / total_corpus_tokens)), 3)
    else:
        isolation_ratio = 0.0

    error_count = sum(1 for issue in issues if issue.severity == "error")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    readiness_score = max(0, min(100, 100 - (error_count * 20) - (warning_count * 7)))

    return HealthReport(
        valid=(error_count == 0),
        readiness_score=readiness_score,
        total_nodes=len(plan.nodes),
        total_stages=len(plan.stages),
        total_corpus_tokens=total_corpus_tokens,
        avg_stage_tokens=avg_stage_tokens,
        isolation_ratio=isolation_ratio,
        execution_order=execution_order,
        stage_metrics=stage_metrics,
        issues=issues,
    )


def _build_nextjs_fullstack_plan(project_name: str | None) -> WorkspacePlan:
    name = project_name or "nextjs-icm-workspace"
    return WorkspacePlan(
        name=name,
        description="Context-first Next.js fullstack workflow separating system charter, API contracts, UI tokens, and verification gates.",
        architecture_style="layered-icm",
        max_stage_tokens=6000,
        nodes=[
            ContextNode(
                id="sys-charter",
                title="Root ICM Charter",
                tier="system",
                path="CONTEXT.md",
                summary="Project invariants, directory boundaries, non-goals, and coding conventions.",
                estimated_tokens=650,
                tags=["invariants", "architecture"],
            ),
            ContextNode(
                id="domain-schema",
                title="Domain & Database Schema",
                tier="domain",
                path="docs/contracts/schema.md",
                summary="Canonical entity types, relations, migrations, and validation rules.",
                estimated_tokens=1100,
                tags=["database", "types"],
            ),
            ContextNode(
                id="api-contract",
                title="HTTP & Server Action Contracts",
                tier="domain",
                path="docs/contracts/api.md",
                summary="Route handlers, request/response DTOs, auth guards, and error envelopes.",
                estimated_tokens=1200,
                tags=["api", "contracts"],
            ),
            ContextNode(
                id="ui-tokens",
                title="UI Design Tokens & Accessibility",
                tier="domain",
                path="docs/contracts/ui-system.md",
                summary="Color palette, typography scale, spacing tokens, and WCAG keyboard rules.",
                estimated_tokens=900,
                tags=["ui", "a11y"],
            ),
            ContextNode(
                id="wf-backend",
                title="Backend Route Playbook",
                tier="workflow",
                path="stages/api-layer.md",
                summary="Step-by-step instructions for implementing validated route handlers and unit tests.",
                estimated_tokens=700,
                tags=["workflow", "backend"],
            ),
            ContextNode(
                id="wf-frontend",
                title="Frontend Component Playbook",
                tier="workflow",
                path="stages/ui-layer.md",
                summary="Guidelines for building client/server components strictly against API DTOs.",
                estimated_tokens=750,
                tags=["workflow", "frontend"],
            ),
            ContextNode(
                id="task-e2e",
                title="Verification & Smoke Checklist",
                tier="task",
                path="stages/verify.md",
                summary="Playwright/Vitest smoke checks, typecheck, and build verification gates.",
                estimated_tokens=500,
                tags=["testing", "qa"],
            ),
        ],
        stages=[
            WorkflowStage(
                id="stage-contracts",
                name="Define Domain & API Contracts",
                objective="Lock down canonical types, schema invariants, and API DTOs before writing runtime code.",
                depends_on=[],
                context_refs=["sys-charter", "domain-schema", "api-contract"],
                exclude_globs=["src/app/**", "tests/e2e/**"],
                entry_criteria=["Product requirements finalized"],
                exit_artifacts=["docs/contracts/schema.md", "src/lib/types.ts"],
                verification_cmd="npx tsc --noEmit",
                token_budget=4000,
            ),
            WorkflowStage(
                id="stage-api",
                name="Implement Backend Handlers",
                objective="Build route handlers and domain services conforming strictly to api-contract.",
                depends_on=["stage-contracts"],
                context_refs=["sys-charter", "domain-schema", "api-contract", "wf-backend"],
                exclude_globs=["src/components/**", "src/app/**/page.tsx"],
                entry_criteria=["src/lib/types.ts compiles cleanly"],
                exit_artifacts=["src/app/api/**/*.ts", "tests/api.test.ts"],
                verification_cmd="npm test -- api",
                token_budget=5000,
            ),
            WorkflowStage(
                id="stage-ui",
                name="Build Frontend Workspace UI",
                objective="Implement accessible App Router pages and interactive views using UI tokens and DTOs.",
                depends_on=["stage-contracts"],
                context_refs=["sys-charter", "api-contract", "ui-tokens", "wf-frontend"],
                exclude_globs=["src/app/api/**", "migrations/**"],
                entry_criteria=["API contracts frozen"],
                exit_artifacts=["src/app/page.tsx", "src/components/**"],
                verification_cmd="npm run lint && npx tsc --noEmit",
                token_budget=5000,
            ),
            WorkflowStage(
                id="stage-verify",
                name="End-to-End Integration Gate",
                objective="Verify full build, integration contracts, and regression suite before handoff.",
                depends_on=["stage-api", "stage-ui"],
                context_refs=["sys-charter", "task-e2e"],
                exclude_globs=["docs/drafts/**"],
                entry_criteria=["API and UI stages pass local checks"],
                exit_artifacts=["build-report.json"],
                verification_cmd="npm run build && npm test",
                token_budget=3000,
            ),
        ],
        metadata={"preset": "nextjs-fullstack", "methodology": "ICM"},
    )


def _build_python_cli_plan(project_name: str | None) -> WorkspacePlan:
    name = project_name or "python-cli-icm"
    return WorkspacePlan(
        name=name,
        description="Zero-dependency Python library and CLI workflow with strict separation between models, engine, and CLI.",
        architecture_style="layered-icm",
        max_stage_tokens=5000,
        nodes=[
            ContextNode(
                id="sys-charter",
                title="Python Charter & Constraints",
                tier="system",
                path="CONTEXT.md",
                summary="Python 3.10+ stdlib-only rules, error handling conventions, and style guide.",
                estimated_tokens=550,
            ),
            ContextNode(
                id="data-models",
                title="Dataclass & Serialization Spec",
                tier="domain",
                path="docs/models.md",
                summary="Immutable/typed dataclasses and JSON schema serialization contracts.",
                estimated_tokens=850,
            ),
            ContextNode(
                id="cli-contract",
                title="CLI Subcommands & Exit Codes",
                tier="domain",
                path="docs/cli-spec.md",
                summary="Subcommand flags, stdout/stderr formatting, and deterministic exit codes.",
                estimated_tokens=750,
            ),
            ContextNode(
                id="test-matrix",
                title="Unittest Verification Matrix",
                tier="task",
                path="docs/test-matrix.md",
                summary="Unit, edge-case, and subprocess CLI test cases.",
                estimated_tokens=600,
            ),
        ],
        stages=[
            WorkflowStage(
                id="stage-models",
                name="Author Core Models",
                objective="Define dataclasses and JSON round-trip serialization.",
                depends_on=[],
                context_refs=["sys-charter", "data-models"],
                exclude_globs=["tests/**"],
                entry_criteria=["Specification reviewed"],
                exit_artifacts=["pkg/models.py"],
                verification_cmd="python -m unittest tests/test_models.py",
                token_budget=3000,
            ),
            WorkflowStage(
                id="stage-cli",
                name="Build CLI & Runner",
                objective="Wire argparse subcommands to core engine functions.",
                depends_on=["stage-models"],
                context_refs=["sys-charter", "cli-contract"],
                exclude_globs=["docs/drafts/**"],
                entry_criteria=["Core models tested"],
                exit_artifacts=["pkg/cli.py", "pkg/__main__.py"],
                verification_cmd="python -m unittest discover -s tests -v",
                token_budget=3000,
            ),
            WorkflowStage(
                id="stage-qa",
                name="Full Suite Verification",
                objective="Run full unittest discovery and verify CLI help/exit codes.",
                depends_on=["stage-cli"],
                context_refs=["sys-charter", "test-matrix"],
                entry_criteria=["CLI implemented"],
                exit_artifacts=["test-summary.txt"],
                verification_cmd="python -m unittest discover -s tests -v",
                token_budget=2500,
            ),
        ],
        metadata={"preset": "python-cli", "methodology": "ICM"},
    )


def _build_agent_skill_plan(project_name: str | None) -> WorkspacePlan:
    name = project_name or "agent-skill-icm"
    return WorkspacePlan(
        name=name,
        description="Context-first workflow for authoring, validating, and evaluating portable AI Agent Skills.",
        architecture_style="skill-driven",
        max_stage_tokens=5000,
        nodes=[
            ContextNode(
                id="sys-charter",
                title="Agent Skill Architecture Charter",
                tier="system",
                path="CONTEXT.md",
                summary="Progressive disclosure principles, minimal context footprint, and safety rules.",
                estimated_tokens=600,
            ),
            ContextNode(
                id="trigger-spec",
                title="Skill Trigger & Frontmatter Spec",
                tier="domain",
                path="docs/trigger-spec.md",
                summary="YAML frontmatter fields, activation triggers, and negative boundaries.",
                estimated_tokens=700,
            ),
            ContextNode(
                id="tool-guardrails",
                title="Tooling & Verification Guardrails",
                tier="workflow",
                path="docs/guardrails.md",
                summary="Deterministic script hooks, validation gates, and output formatting rules.",
                estimated_tokens=800,
            ),
            ContextNode(
                id="eval-rubric",
                title="Skill Evaluation Rubric",
                tier="task",
                path="docs/eval-rubric.md",
                summary="Prompt scenarios testing activation precision and output compliance.",
                estimated_tokens=650,
            ),
        ],
        stages=[
            WorkflowStage(
                id="stage-spec",
                name="Design Skill Triggers & Scope",
                objective="Define concise frontmatter and explicit when-to-use / when-not-to-use criteria.",
                depends_on=[],
                context_refs=["sys-charter", "trigger-spec"],
                entry_criteria=["Target workflow identified"],
                exit_artifacts=["SKILL.md"],
                verification_cmd="python -m icm_architect validate icm-plan.json",
                token_budget=3000,
            ),
            WorkflowStage(
                id="stage-scripts",
                name="Implement Supporting Scripts",
                objective="Add deterministic CLI helpers that keep context windows lean.",
                depends_on=["stage-spec"],
                context_refs=["sys-charter", "tool-guardrails"],
                entry_criteria=["Skill triggers approved"],
                exit_artifacts=["scripts/run.py"],
                verification_cmd="python -m unittest discover -s tests -v",
                token_budget=3000,
            ),
            WorkflowStage(
                id="stage-eval",
                name="Evaluate Skill Compliance",
                objective="Verify agent execution adheres to context routing and guardrails.",
                depends_on=["stage-scripts"],
                context_refs=["sys-charter", "eval-rubric"],
                entry_criteria=["Supporting scripts pass unit tests"],
                exit_artifacts=["eval-report.md"],
                verification_cmd="python -m unittest discover -s tests -v",
                token_budget=2500,
            ),
        ],
        metadata={"preset": "agent-skill", "methodology": "ICM"},
    )
