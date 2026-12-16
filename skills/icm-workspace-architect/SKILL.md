---
name: icm-workspace-architect
description: Design, validate, and scaffold an ICM (Interpreted Context Methodology) context-first coding workflow before writing implementation code. Use when starting a new feature, repository, or multi-stage agent workflow where minimizing context rot, scoping token budgets, and enforcing contract-first stages are critical.
---

# ICM Workspace Architect Skill

Design a **context-first workspace blueprint** before writing application code. Instead of loading an entire repository into every prompt (causing context rot and instruction drift), decompose the project into layered context nodes and isolated execution stages.

## Core Principles

1. **Four-Tier Context Hierarchy**:
   - **L0 `system`**: Root invariants, repository rules, and non-goals (`CONTEXT.md`).
   - **L1 `domain`**: Canonical schemas, API DTO contracts, and design tokens.
   - **L2 `workflow`**: Stage-specific playbooks and guardrails (`stages/<id>.md`).
   - **L3 `task`**: Ephemeral checklists and verification gates.
2. **Scoped Stage Windows**: Each `WorkflowStage` loads only its explicit `context_refs` and declares `exclude_globs` for out-of-scope directories.
3. **Contract-First DAG**: Stages form an acyclic dependency graph (`depends_on`) with explicit `exit_artifacts` and a deterministic `verification_cmd`.

## Workflow

### Step 1: Initialize a Plan

Generate a starter `icm-plan.json` from a built-in preset (`nextjs-fullstack`, `python-cli`, or `agent-skill`) or author one directly:

```bash
python -m icm_architect init --preset nextjs-fullstack --name my-app --output icm-plan.json
```

### Step 2: Validate Context Hygiene & Token Budgets

Check for dependency cycles, dangling `context_refs`, orphaned nodes, missing verification gates, and stage token overflows:

```bash
python -m icm_architect validate icm-plan.json
```

Target:
- `valid == true` (zero `error` diagnostics)
- `readiness_score >= 85`
- `isolation_ratio >= 0.30` for multi-stage plans (each stage reads only a focused slice of total context)

### Step 3: Scaffold Workspace Artifacts

Materialize `CONTEXT.md`, per-stage playbooks (`stages/*.md`), `icm-graph.mmd`, and a tailored `SKILL.md`:

```bash
python -m icm_architect scaffold icm-plan.json --out-dir ./icm-workspace
```

### Step 4: Execute Stage-by-Stage

For each stage in topological `execution_order`:
1. Read **only** the `context_refs` listed in `stages/<stage-id>.md`.
2. Verify all `entry_criteria` are satisfied.
3. Produce the `exit_artifacts`.
4. Run `verification_cmd` and confirm exit code `0` before advancing to dependent stages.
