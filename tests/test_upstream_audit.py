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
        pnpm.write_text('#!/bin/bash\necho "$*" >> calls\nexit "${FAKE_EXIT:-0}"\n')
        pnpm.chmod(0o755)
        self.manifest = self.cwd / "test/vitest/vitest.test-shards.mjs"
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text(
            "export const fullSuiteVitestShards = Array.from({length:13},"
            " (_,i) => ({config:'test/vitest/vitest.'+i+'.config.ts'}));"
        )

    def invoke(self, task, code=0):
        env = dict(os.environ, PATH=f"{self.cwd}:{os.environ['PATH']}", FAKE_EXIT=str(code))
        return subprocess.run(["bash", str(SCRIPT), task], cwd=self.cwd, env=env,
                              capture_output=True, text=True, timeout=10)

    def test_each_config_runs_exactly_once(self):
        for task in ("test-1", "test-2", "test-3", "test-4"):
            result = self.invoke(task)
            self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(call.startswith("test test/vitest/") for call in calls))
        self.assertCountEqual([arg for call in calls for arg in call.split()[1:]],
                              [f"test/vitest/vitest.{i}.config.ts" for i in range(13)])

    def test_empty_group_cannot_fall_back_to_full_suite(self):
        self.manifest.write_text("export const fullSuiteVitestShards = [];")
        self.assertNotEqual(self.invoke("test-1").returncode, 0)
        self.assertNotEqual(self.invoke("test-5").returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_check_and_test_preserve_failures(self):
        for task in ("check", "test-2"):
            self.assertEqual(self.invoke(task, 23).returncode, 23)
        self.assertEqual(self.calls.read_text().splitlines()[0], "check --timed")
