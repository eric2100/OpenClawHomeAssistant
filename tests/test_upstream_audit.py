import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/verify_upstream.sh"


@unittest.skipUnless(shutil.which("node"), "Node is required for the upstream manifest")
class UpstreamAuditTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)
        self.calls = self.cwd / "calls"
        pnpm = self.cwd / "pnpm"
        pnpm.write_text('#!/bin/bash\necho "$NODE_OPTIONS $OPENCLAW_VITEST_MAX_WORKERS" > limits\necho "$*" >> calls\nexit "${FAKE_EXIT:-0}"\n')
        pnpm.chmod(0o755)
        self.manifest = self.cwd / "test/vitest/vitest.test-shards.mjs"
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text(
            "export const fullSuiteVitestShards = Array.from({length:13},"
            " (_,i) => ({name:['core-runtime','core-tooling','agentic','extensions'][i] ?? 'small-'+i,config:'test/vitest/vitest.'+i+'.config.ts'}));"
        )

    def invoke(self, task, code=0):
        env = dict(os.environ, PATH=f"{self.cwd}:{os.environ['PATH']}", FAKE_EXIT=str(code))
        return subprocess.run(["bash", str(SCRIPT), task], cwd=self.cwd, env=env,
                              capture_output=True, text=True, timeout=10)

    def test_root_checkout(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertNotIn("path: upstream", workflow)
        self.assertNotIn("working-directory: upstream", workflow)
        self.assertIn('git rev-parse --show-toplevel', workflow)

    def test_complete_non_overlapping_matrix(self):
        result = self.invoke("plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        tasks = json.loads(result.stdout)["task"]
        self.assertEqual(len(set(tasks)), len(tasks))
        for task in tasks:
            result = self.invoke(task)
            self.assertEqual(result.returncode, 0, result.stderr)
        expected = ["check --timed --stage " + stage
                    for stage in ("preflight", "typecheck", "lint", "policy")]
        for i, count in enumerate([16, 10, 24, 8] + [1] * 9):
            command = f"test test/vitest/vitest.{i}.config.ts"
            for part in range(1, count + 1):
                expected.append(command + (f" --shard={part}/{count}" if count > 1 else ""))
        self.assertCountEqual(self.calls.read_text().splitlines(), expected)

    def test_agentic_limits_memory_pressure(self):
        self.assertEqual(self.invoke("test-agentic-1").returncode, 0)
        self.assertIn("--max-old-space-size=6144 2", (self.cwd / "limits").read_text())

    def test_runtime_uses_private_node(self):
        self.assertEqual(self.invoke("test-core-runtime-16").returncode, 0)
        self.assertEqual((self.cwd / "limits").read_text().split()[-1], "2")
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertIn('install -m 700 "$(command -v node)" "$private_bin/node"', workflow)
        self.assertIn('echo "$private_bin" >> "$GITHUB_PATH"', workflow)

    def test_invalid_selection_never_runs_full_suite(self):
        for task in ("test-core-runtime-17", "unknown", "check-other"):
            self.assertNotEqual(self.invoke(task).returncode, 0)
        for value in ("[]", "Array(13).fill({name:'a',config:'test/vitest/vitest.a.config.ts'})",
                      "[{name:'a',config:'../outside'}]"):
            self.manifest.write_text("export const fullSuiteVitestShards = " + value)
            self.assertNotEqual(self.invoke("plan").returncode, 0)
            self.assertNotEqual(self.invoke("test-core-runtime-1").returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_check_and_test_preserve_failures(self):
        for task in ("check-lint", "test-core-runtime-2"):
            self.assertEqual(self.invoke(task, 23).returncode, 23)
