# ICM Workspace Architect Skill & Planner

[![CI](https://github.com/nazaa-arch/icm-workspace-architect-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/nazaa-arch/icm-workspace-architect-skill/actions/workflows/ci.yml) ![Update](https://img.shields.io/badge/label-update%20%7C%202026--12--19-2ea44f) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

An **ICM (Interpreted Context Methodology)** agent skill, zero-dependency Python CLI, and Next.js interactive planner for designing **context-first coding workflows** before writing implementation code.

Inspired by the context-first engineering movement (`RinDig/icm-architect`), this repository helps developers and AI coding agents prevent **context rot**, token budget overflows, and architectural drift by organizing workspaces into layered context nodes and isolated execution stages.

## Purpose & Key Features

- **Four-Tier Context Architecture (L0–L3)**:
  - **L0 `system`**: Root invariants and boundaries (`CONTEXT.md`).
  - **L1 `domain`**: Canonical schemas, API DTOs, and design tokens.
  - **L2 `workflow`**: Stage-scoped execution playbooks (`stages/*.md`).
  - **L3 `task`**: Ephemeral checklists and verification gates.
- **Zero-Dependency Python Core (`icm_architect`)**:
  - Built exclusively with the Python standard library (Python 3.10+).
  - Validates stage dependency DAGs, detects cycles, flags orphaned context nodes, checks per-stage token budgets, and computes a **Readiness Score** and **Context Isolation Ratio**.
  - Scaffolds `CONTEXT.md`, `stages/<stage-id>.md`, `icm-graph.mmd` (Mermaid DAG), `SKILL.md`, and `icm-plan.json`.
- **Portable Agent Skill (`skills/icm-workspace-architect/SKILL.md`)**:
  - Ready-to-use `SKILL.md` instructing AI coding agents to plan, validate, and scaffold context boundaries before coding.
- **Interactive Next.js + TypeScript Planner (`src/`)**:
  - Mirrors the Python validation and analysis engine in `src/lib/icm.ts`.
  - Lets teams switch presets (`nextjs-fullstack`, `python-cli`, `agent-skill`), toggle per-stage context references, add custom context nodes, inspect live token utilization, and copy `icm-plan.json` or `CONTEXT.md`.

## Repository Architecture

```text
icm-workspace-architect-skill/
├── icm_architect/              # Zero-dependency Python package & CLI
│   ├── __init__.py
│   ├── __main__.py             # `python -m icm_architect` entrypoint
│   ├── models.py               # ContextNode, WorkflowStage, WorkspacePlan, HealthReport
│   ├── planner.py              # Presets, token estimator, topological sort, validator
│   ├── scaffold.py             # CONTEXT.md, stage playbooks, Mermaid, SKILL.md generators
│   └── cli.py                  # `presets`, `init`, `validate`, `scaffold` subcommands
├── skills/
│   └── icm-workspace-architect/
│       └── SKILL.md            # Installable Agent Skill
├── src/
│   ├── lib/icm.ts              # TypeScript core engine mirroring Python logic
│   └── app/                    # Next.js App Router interactive planner UI
├── tests/                      # Python unittest suite
├── pyproject.toml
├── package.json
└── tsconfig.json
```

## Installation

### Python CLI (Zero Dependencies)

Requires Python 3.10+. No `pip install` needed to run directly from the repository:

```bash
python -m icm_architect --help
```

Optional editable install for the `icm-architect` console script:

```bash
pip install -e .
```

### Next.js Planner UI (Optional)

```bash
npm install
npm run dev
```

Open `http://localhost:3000` to use the interactive ICM Workspace Planner.

## Usage Examples

### 1. List Built-in Presets

```bash
python -m icm_architect presets
```

### 2. Initialize a Workspace Plan

```bash
python -m icm_architect init --preset nextjs-fullstack --name acme-portal --output icm-plan.json
```

### 3. Validate Context Hygiene & Token Budgets

```bash
python -m icm_architect validate icm-plan.json
```

Example output:

```text
[PASS] acme-portal | Readiness: 100/100 | Isolation: 53.9%
Order: stage-contracts -> stage-api -> stage-ui -> stage-verify
  - stage-contracts: 2950/4000 tok (73.8%), refs=3
  - stage-api: 3650/5000 tok (73.0%), refs=4
  - stage-ui: 3500/5000 tok (70.0%), refs=4
  - stage-verify: 1150/3000 tok (38.3%), refs=2
```

Pass `--json` for machine-readable CI/agent output:

```bash
python -m icm_architect validate icm-plan.json --json
```

### 4. Scaffold ICM Workspace Files

```bash
python -m icm_architect scaffold icm-plan.json --out-dir ./icm-workspace
```

This generates:
- `icm-workspace/CONTEXT.md`
- `icm-workspace/SKILL.md`
- `icm-workspace/icm-graph.mmd`
- `icm-workspace/icm-plan.json`
- `icm-workspace/stages/<stage-id>.md`

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT License — Copyright (c) 2026 Muhammad Naza Firmansyah. See [LICENSE](LICENSE).
