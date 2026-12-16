import unittest

from icm_architect.models import ContextNode, WorkflowStage, WorkspacePlan
from icm_architect.planner import (
    build_preset_plan,
    estimate_tokens,
    get_preset_names,
    topological_sort_stages,
    validate_and_analyze,
)


class TestModelsAndPlanner(unittest.TestCase):
    def test_workspace_plan_json_round_trip(self) -> None:
        original = build_preset_plan("python-cli", project_name="demo-cli")
        raw = original.to_json()
        restored = WorkspacePlan.from_json(raw)

        self.assertEqual(restored.name, "demo-cli")
        self.assertEqual(len(restored.nodes), len(original.nodes))
        self.assertEqual(len(restored.stages), len(original.stages))
        self.assertEqual(restored.stages[0].id, original.stages[0].id)

    def test_estimate_tokens(self) -> None:
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("   \n\t "), 0)
        self.assertGreaterEqual(estimate_tokens("hello"), 1)
        short = estimate_tokens("short prompt")
        longer = estimate_tokens("short prompt " * 20)
        self.assertGreater(longer, short)

    def test_all_presets_are_valid_with_high_readiness(self) -> None:
        names = get_preset_names()
        self.assertEqual(names, ["nextjs-fullstack", "python-cli", "agent-skill"])

        for preset in names:
            plan = build_preset_plan(preset)
            report = validate_and_analyze(plan)
            self.assertTrue(report.valid, msg=f"Preset {preset} failed validation: {report.issues}")
            self.assertGreaterEqual(report.readiness_score, 90)
            self.assertGreater(report.isolation_ratio, 0.0)
            self.assertEqual(len(report.execution_order), len(plan.stages))

    def test_unknown_preset_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            build_preset_plan("unknown-stack")

    def test_topological_sort_and_cycle_detection(self) -> None:
        stages = [
            WorkflowStage(id="a", name="A", objective="", depends_on=[]),
            WorkflowStage(id="b", name="B", objective="", depends_on=["a"]),
            WorkflowStage(id="c", name="C", objective="", depends_on=["a"]),
            WorkflowStage(id="d", name="D", objective="", depends_on=["b", "c"]),
        ]
        order, cycles = topological_sort_stages(stages)
        self.assertEqual(cycles, [])
        self.assertEqual(order[0], "a")
        self.assertEqual(order[-1], "d")

        cyclic = [
            WorkflowStage(id="s1", name="S1", objective="", depends_on=["s2"]),
            WorkflowStage(id="s2", name="S2", objective="", depends_on=["s1"]),
        ]
        order_c, cycles_c = topological_sort_stages(cyclic)
        self.assertEqual(order_c, [])
        self.assertTrue(len(cycles_c) >= 1)

    def test_validation_catches_errors_and_warnings(self) -> None:
        plan = WorkspacePlan(
            name="",
            description="Broken plan",
            max_stage_tokens=500,
            nodes=[
                ContextNode(
                    id="n1",
                    title="Sys",
                    tier="invalid-tier",
                    path="CONTEXT.md",
                    summary="",
                    estimated_tokens=600,
                ),
                ContextNode(
                    id="n1",
                    title="Dup",
                    tier="system",
                    path="DUP.md",
                    summary="",
                    estimated_tokens=100,
                ),
                ContextNode(
                    id="orphan",
                    title="Orphan",
                    tier="task",
                    path="orphan.md",
                    summary="",
                    estimated_tokens=0,
                ),
            ],
            stages=[
                WorkflowStage(
                    id="st1",
                    name="Stage 1",
                    objective="Test",
                    depends_on=["st1", "missing-dep"],
                    context_refs=["n1", "n1", "missing-node"],
                    token_budget=400,
                ),
            ],
        )

        report = validate_and_analyze(plan)
        codes = {issue.code for issue in report.issues}

        self.assertFalse(report.valid)
        self.assertIn("ERR_EMPTY_PLAN_NAME", codes)
        self.assertIn("ERR_DUPLICATE_NODE_ID", codes)
        self.assertIn("ERR_INVALID_TIER", codes)
        self.assertIn("ERR_SELF_DEPENDENCY", codes)
        self.assertIn("ERR_UNKNOWN_DEPENDENCY", codes)
        self.assertIn("ERR_UNKNOWN_CONTEXT_REF", codes)
        self.assertIn("ERR_STAGE_BUDGET_EXCEEDED", codes)
        self.assertIn("WARN_DUPLICATE_CONTEXT_REF", codes)
        self.assertIn("WARN_ORPHAN_NODE", codes)
        self.assertIn("WARN_ZERO_TOKEN_NODE", codes)
        self.assertIn("WARN_MISSING_EXIT_ARTIFACTS", codes)
        self.assertIn("WARN_MISSING_VERIFICATION", codes)

    def test_low_isolation_warning_on_bloated_stage(self) -> None:
        nodes = [
            ContextNode(id=f"n{i}", title=f"Node {i}", tier="domain", path=f"n{i}.md", summary="", estimated_tokens=200)
            for i in range(4)
        ]
        plan = WorkspacePlan(
            name="bloated",
            description="Too much context loaded in one stage",
            max_stage_tokens=2000,
            nodes=nodes,
            stages=[
                WorkflowStage(
                    id="s1",
                    name="All-in-one",
                    objective="Loads every node",
                    context_refs=["n0", "n1", "n2", "n3"],
                    exit_artifacts=["out.txt"],
                    verification_cmd="echo ok",
                    token_budget=2000,
                ),
                WorkflowStage(
                    id="s2",
                    name="Follow-up",
                    objective="Minimal",
                    depends_on=["s1"],
                    context_refs=["n0"],
                    exit_artifacts=["done.txt"],
                    verification_cmd="echo ok",
                    token_budget=1000,
                ),
            ],
        )
        report = validate_and_analyze(plan)
        codes = {issue.code for issue in report.issues}
        self.assertIn("WARN_LOW_ISOLATION", codes)


if __name__ == "__main__":
    unittest.main()
