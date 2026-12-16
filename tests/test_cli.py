import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from icm_architect.cli import main


class TestCLI(unittest.TestCase):
    def test_presets_command(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(["presets"])
        self.assertEqual(code, 0)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(lines, ["nextjs-fullstack", "python-cli", "agent-skill"])

    def test_init_validate_and_scaffold_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            plan_path = tmp_path / "icm-plan.json"
            out_dir = tmp_path / "out"

            # init
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main(["init", "--preset", "agent-skill", "--name", "skill-demo", "--output", str(plan_path)])
            self.assertEqual(code, 0)
            self.assertTrue(plan_path.exists())

            # init without --force fails on existing file
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code_dup = main(["init", "--output", str(plan_path)])
            self.assertEqual(code_dup, 1)

            # validate --json
            val_out = io.StringIO()
            with redirect_stdout(val_out):
                code_val = main(["validate", str(plan_path), "--json"])
            self.assertEqual(code_val, 0)
            report = json.loads(val_out.getvalue())
            self.assertTrue(report["valid"])
            self.assertEqual(report["total_stages"], 3)

            # scaffold
            scaf_out = io.StringIO()
            with redirect_stdout(scaf_out):
                code_scaf = main(["scaffold", str(plan_path), "--out-dir", str(out_dir)])
            self.assertEqual(code_scaf, 0)
            self.assertTrue((out_dir / "CONTEXT.md").exists())
            self.assertTrue((out_dir / "stages" / "stage-spec.md").exists())

    def test_validate_invalid_plan_returns_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_plan = Path(tmp) / "bad.json"
            bad_plan.write_text(
                json.dumps({"name": "bad", "description": "", "nodes": [], "stages": []}),
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main(["validate", str(bad_plan)])
            self.assertEqual(code, 2)
            self.assertIn("[FAIL]", stdout.getvalue())

    def test_module_subprocess_entrypoint(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [sys.executable, "-m", "icm_architect", "presets"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("nextjs-fullstack", proc.stdout)


if __name__ == "__main__":
    unittest.main()
