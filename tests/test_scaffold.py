import tempfile
import unittest
from pathlib import Path

from icm_architect.planner import build_preset_plan
from icm_architect.scaffold import (
    render_mermaid_graph,
    render_root_context,
    render_skill_markdown,
    render_stage_playbook,
    scaffold_workspace,
)


class TestScaffold(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = build_preset_plan("nextjs-fullstack", project_name="sample-next")

    def test_render_root_context_contains_layers_and_order(self) -> None:
        md = render_root_context(self.plan)
        self.assertIn("# sample-next — ICM Workspace Context", md)
        self.assertIn("L0 System Charter", md)
        self.assertIn("stage-contracts -> stage-api -> stage-ui -> stage-verify", md)

    def test_render_stage_playbook_contains_scoped_refs_and_excludes(self) -> None:
        stage = self.plan.stages[0]
        playbook = render_stage_playbook(self.plan, stage)
        self.assertIn(f"# Stage: {stage.name}", playbook)
        self.assertIn("sys-charter", playbook)
        self.assertIn("src/app/**", playbook)
        self.assertIn("npx tsc --noEmit", playbook)

    def test_render_mermaid_graph_structure(self) -> None:
        mmd = render_mermaid_graph(self.plan)
        self.assertTrue(mmd.startswith("flowchart LR"))
        self.assertIn("stage_contracts --> stage_api", mmd)
        self.assertIn("ctx_sys_charter -.-> stage_contracts", mmd)

    def test_render_skill_markdown_has_frontmatter(self) -> None:
        skill = render_skill_markdown(self.plan)
        self.assertTrue(skill.startswith("---\nname: sample-next-icm-workflow"))
        self.assertIn("## Execution Stages", skill)

    def test_scaffold_workspace_writes_and_protects_existing_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "workspace"
            written = scaffold_workspace(self.plan, out_dir, overwrite=False)

            self.assertEqual(len(written), 4 + len(self.plan.stages))
            self.assertTrue((out_dir / "CONTEXT.md").exists())
            self.assertTrue((out_dir / "SKILL.md").exists())
            self.assertTrue((out_dir / "icm-graph.mmd").exists())
            self.assertTrue((out_dir / "icm-plan.json").exists())
            self.assertTrue((out_dir / "stages" / "stage-contracts.md").exists())

            with self.assertRaises(FileExistsError):
                scaffold_workspace(self.plan, out_dir, overwrite=False)

            overwritten = scaffold_workspace(self.plan, out_dir, overwrite=True)
            self.assertEqual(len(overwritten), len(written))


if __name__ == "__main__":
    unittest.main()
