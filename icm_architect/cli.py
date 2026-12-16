"""Command-line interface for ICM Workspace Architect."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .models import WorkspacePlan
from .planner import build_preset_plan, get_preset_names, validate_and_analyze
from .scaffold import scaffold_workspace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="icm_architect",
        description="ICM Workspace Architect: plan, validate, and scaffold context-first workflows.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # presets
    subparsers.add_parser("presets", help="List built-in ICM workspace presets.")

    # init
    init_parser = subparsers.add_parser("init", help="Create a starter icm-plan.json from a preset.")
    init_parser.add_argument(
        "--preset",
        default="nextjs-fullstack",
        choices=get_preset_names(),
        help="Preset template to initialize.",
    )
    init_parser.add_argument("--name", default=None, help="Custom project/workspace name.")
    init_parser.add_argument(
        "--output",
        default="icm-plan.json",
        help="Destination JSON file path (default: icm-plan.json).",
    )
    init_parser.add_argument("--force", action="store_true", help="Overwrite if file exists.")

    # validate
    val_parser = subparsers.add_parser("validate", help="Validate an icm-plan.json and inspect health metrics.")
    val_parser.add_argument("plan_path", help="Path to icm-plan.json.")
    val_parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")

    # scaffold
    scaf_parser = subparsers.add_parser("scaffold", help="Generate CONTEXT.md, stage playbooks, Mermaid DAG, and SKILL.md.")
    scaf_parser.add_argument("plan_path", help="Path to icm-plan.json.")
    scaf_parser.add_argument(
        "--out-dir",
        default="./icm-workspace",
        help="Output directory for generated files.",
    )
    scaf_parser.add_argument("--force", action="store_true", help="Overwrite existing scaffold files.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "presets":
        for name in get_preset_names():
            print(name)
        return 0

    if args.command == "init":
        out_path = Path(args.output)
        if out_path.exists() and not args.force:
            print(f"Error: '{out_path}' already exists. Pass --force to overwrite.", file=sys.stderr)
            return 1
        plan = build_preset_plan(args.preset, project_name=args.name)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(plan.to_json() + "\n", encoding="utf-8")
        print(f"Initialized '{plan.name}' ({args.preset}) -> {out_path}")
        return 0

    if args.command == "validate":
        plan_file = Path(args.plan_path)
        if not plan_file.exists():
            print(f"Error: Plan file '{plan_file}' not found.", file=sys.stderr)
            return 1
        plan = WorkspacePlan.from_json(plan_file.read_text(encoding="utf-8"))
        report = validate_and_analyze(plan)
        if args.as_json:
            print(json.dumps(report.to_dict(), indent=2))
        else:
            status = "PASS" if report.valid else "FAIL"
            print(f"[{status}] {plan.name} | Readiness: {report.readiness_score}/100 | Isolation: {round(report.isolation_ratio * 100, 1)}%")
            print(f"Order: {' -> '.join(report.execution_order) if report.execution_order else 'UNRESOLVED'}")
            for metric in report.stage_metrics:
                print(
                    f"  - {metric.stage_id}: {metric.loaded_tokens}/{metric.token_budget} tok "
                    f"({metric.utilization_pct}%), refs={metric.context_refs_count}"
                )
            if report.issues:
                print("Issues:")
                for issue in report.issues:
                    print(f"  [{issue.severity.upper()}] {issue.code}: {issue.message}")
        return 0 if report.valid else 2

    if args.command == "scaffold":
        plan_file = Path(args.plan_path)
        if not plan_file.exists():
            print(f"Error: Plan file '{plan_file}' not found.", file=sys.stderr)
            return 1
        plan = WorkspacePlan.from_json(plan_file.read_text(encoding="utf-8"))
        report = validate_and_analyze(plan)
        if not report.valid:
            print("Error: Cannot scaffold invalid plan. Run 'validate' for details.", file=sys.stderr)
            return 2
        try:
            written = scaffold_workspace(plan, Path(args.out_dir), overwrite=args.force)
        except FileExistsError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(f"Scaffolded {len(written)} files into {args.out_dir}:")
        for path in written:
            print(f"  - {path}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
