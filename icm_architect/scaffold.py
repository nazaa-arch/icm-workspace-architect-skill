"""Scaffold generators for ICM workspace artifacts (CONTEXT.md, stages, Mermaid, SKILL.md)."""

from __future__ import annotations

from pathlib import Path

from .models import TIER_LABELS, ContextNode, HealthReport, WorkflowStage, WorkspacePlan
from .planner import validate_and_analyze


def render_root_context(plan: WorkspacePlan, report: HealthReport | None = None) -> str:
    """Render the root CONTEXT.md file summarizing layers, routing rules, and stages."""
    active_report = report or validate_and_analyze(plan)
    lines: list[str] = [
        f"# {plan.name} — ICM Workspace Context",
        "",
        f"> {plan.description}",
        "",
        f"- **Architecture Style:** `{plan.architecture_style}`",
        f"- **Workspace Stage Token Cap:** `{plan.max_stage_tokens}` tokens",
        f"- **Readiness Score:** `{active_report.readiness_score}/100`",
        f"- **Context Isolation Ratio:** `{round(active_report.isolation_ratio * 100, 1)}%`",
        "",
        "## Context Layers (Progressive Disclosure)",
        "",
        "| ID | Tier | Title | Path | Est. Tokens |",
        "| --- | --- | --- | --- | ---: |",
    ]
    for node in plan.nodes:
        tier_label = TIER_LABELS.get(node.tier, node.tier)
        lines.append(
            f"| `{node.id}` | {tier_label} | {node.title} | `{node.path}` | {node.estimated_tokens} |"
        )

    lines.extend(
        [
            "",
            "## Stage Execution Pipeline",
            "",
        ]
    )
    order_str = " -> ".join(active_report.execution_order) if active_report.execution_order else "Unresolved (see validation errors)"
    lines.append(f"**Execution Order:** `{order_str}`")
    lines.append("")
    lines.append("| Stage | Depends On | Context Refs | Token Budget | Verification |")
    lines.append("| --- | --- | --- | ---: | --- |")

    for stage in plan.stages:
        deps = ", ".join(stage.depends_on) if stage.depends_on else "—"
        refs = ", ".join(stage.context_refs) if stage.context_refs else "—"
        ver = f"`{stage.verification_cmd}`" if stage.verification_cmd else "—"
        lines.append(f"| `{stage.id}` | {deps} | {refs} | {stage.token_budget} | {ver} |")

    lines.extend(
        [
            "",
            "## Context-First Rules",
            "",
            "1. Load **only** the `context_refs` assigned to your active stage (`stages/<stage-id>.md`).",
            "2. Do not pull excluded globs into the working prompt unless a blocking dependency requires it.",
            "3. Satisfy all `exit_artifacts` and run `verification_cmd` before advancing to dependent stages.",
            "",
        ]
    )
    return "\n".join(lines)


def render_stage_playbook(
    plan: WorkspacePlan,
    stage: WorkflowStage,
    node_map: dict[str, ContextNode] | None = None,
) -> str:
    """Render a focused stage playbook markdown document."""
    lookup = node_map or {node.id: node for node in plan.nodes}
    loaded_tokens = sum(
        lookup[ref].estimated_tokens for ref in dict.fromkeys(stage.context_refs) if ref in lookup
    )
    lines: list[str] = [
        f"# Stage: {stage.name} (`{stage.id}`)",
        "",
        f"**Workspace:** `{plan.name}`  ",
        f"**Token Budget:** `{loaded_tokens} / {stage.token_budget}` tokens",
        "",
        "## Objective",
        "",
        stage.objective or "_No objective specified._",
        "",
        "## Scoped Context (Load These Only)",
        "",
    ]

    if stage.context_refs:
        for ref in dict.fromkeys(stage.context_refs):
            node = lookup.get(ref)
            if node:
                lines.append(
                    f"- **`{node.id}`** ([`{node.path}`]({node.path})) — {node.title} (~{node.estimated_tokens} tok): {node.summary}"
                )
            else:
                lines.append(f"- **`{ref}`** — _(unresolved node reference)_")
    else:
        lines.append("- _None_")

    lines.extend(["", "## Excluded Paths (Prevent Context Rot)", ""])
    if stage.exclude_globs:
        for glob in stage.exclude_globs:
            lines.append(f"- `{glob}`")
    else:
        lines.append("- _None_")

    lines.extend(["", "## Entry Criteria", ""])
    if stage.entry_criteria:
        for item in stage.entry_criteria:
            lines.append(f"- [ ] {item}")
    else:
        lines.append("- _Ready on dependency completion_")

    lines.extend(["", "## Exit Artifacts", ""])
    if stage.exit_artifacts:
        for item in stage.exit_artifacts:
            lines.append(f"- `{item}`")
    else:
        lines.append("- _None defined_")

    lines.extend(["", "## Verification Gate", ""])
    if stage.verification_cmd:
        lines.extend(["```bash", stage.verification_cmd, "```"])
    else:
        lines.append("_No verification command specified._")

    lines.append("")
    return "\n".join(lines)


def render_mermaid_graph(plan: WorkspacePlan) -> str:
    """Render a Mermaid flowchart visualizing stage dependencies and scoped context nodes."""
    lines: list[str] = ["flowchart LR"]

    for stage in plan.stages:
        safe_label = stage.name.replace('"', "'")
        lines.append(f'    {_mermaid_id(stage.id)}["{safe_label} ({stage.id})"]')

    for stage in plan.stages:
        target_id = _mermaid_id(stage.id)
        for dep in stage.depends_on:
            lines.append(f"    {_mermaid_id(dep)} --> {target_id}")

    for node in plan.nodes:
        safe_title = node.title.replace('"', "'")
        lines.append(f'    ctx_{_mermaid_id(node.id)}(["{safe_title} · {node.tier}"])')

    for stage in plan.stages:
        stage_node_id = _mermaid_id(stage.id)
        for ref in dict.fromkeys(stage.context_refs):
            lines.append(f"    ctx_{_mermaid_id(ref)} -.-> {stage_node_id}")

    return "\n".join(lines) + "\n"


def render_skill_markdown(plan: WorkspacePlan) -> str:
    """Render a portable Agent SKILL.md tailored to the WorkspacePlan."""
    report = validate_and_analyze(plan)
    order = report.execution_order or [stage.id for stage in plan.stages]
    stage_map = {stage.id: stage for stage in plan.stages}

    lines: list[str] = [
        "---",
        f"name: {plan.name}-icm-workflow",
        f"description: Context-first ICM execution workflow for {plan.name}. Load only stage-scoped context before editing code.",
        "---",
        "",
        f"# {plan.name} — ICM Workflow Skill",
        "",
        plan.description,
        "",
        "## When to Use",
        "",
        "- Before implementing features, refactors, or fixes inside this workspace.",
        "- Whenever selecting which files and contracts belong in the active context window.",
        "",
        "## Execution Stages",
        "",
    ]

    for idx, sid in enumerate(order, start=1):
        stage = stage_map.get(sid)
        if not stage:
            continue
        refs = ", ".join(f"`{r}`" for r in stage.context_refs) or "none"
        lines.append(f"{idx}. **{stage.name}** (`stages/{stage.id}.md`)")
        lines.append(f"   - Objective: {stage.objective}")
        lines.append(f"   - Context Refs: {refs} (budget: {stage.token_budget} tokens)")
        if stage.verification_cmd:
            lines.append(f"   - Verify: `{stage.verification_cmd}`")

    lines.append("")
    return "\n".join(lines)


def scaffold_workspace(
    plan: WorkspacePlan,
    output_dir: Path,
    overwrite: bool = False,
) -> list[Path]:
    """Materialize ICM workspace artifacts onto disk and return written file paths."""
    report = validate_and_analyze(plan)
    node_map = {node.id: node for node in plan.nodes}

    files: dict[Path, str] = {
        output_dir / "icm-plan.json": plan.to_json() + "\n",
        output_dir / "CONTEXT.md": render_root_context(plan, report),
        output_dir / "icm-graph.mmd": render_mermaid_graph(plan),
        output_dir / "SKILL.md": render_skill_markdown(plan),
    }

    for stage in plan.stages:
        files[output_dir / "stages" / f"{stage.id}.md"] = render_stage_playbook(
            plan, stage, node_map
        )

    if not overwrite:
        existing = [str(path) for path in files if path.exists()]
        if existing:
            raise FileExistsError(
                "Target files already exist (pass overwrite=True / --force): "
                + ", ".join(existing)
            )

    written: list[Path] = []
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)

    return written


def _mermaid_id(raw: str) -> str:
    return "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in raw)
