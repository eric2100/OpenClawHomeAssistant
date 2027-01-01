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

    def test_audit_push_targets(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        push = workflow.split("  push:", 1)[1].split("  workflow_dispatch:", 1)[0]
        self.assertIn("branches: [audit/upstream-20261221-ha17, candidate]", push)
        self.assertEqual(
            [line.strip()[2:] for line in push.splitlines() if line.strip().startswith("- ")],
            [".github/workflows/verify-upstream-ha17.yml", "scripts/verify_upstream.sh",
             "scripts/gateway-stream-wait.patch", "scripts/media-state-close.patch",
             "scripts/onepassword-resolver-close.patch",
             "tests/test_upstream_audit.py"],
        )

    def test_media_fixture_waits_for_database_close_before_cleanup(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertIn('git apply "$RUNNER_TEMP/audit/scripts/media-state-close.patch"', workflow)
        path = self.cwd / "src/agents/openclaw-tools.media-workspace.test.ts"
        path.parent.mkdir(parents=True)
        path.write_text("\n" * 5 + """import { useAutoCleanupTempDirTracker } from "../../test/helpers/temp-dir.js";
import { getMediaDir, saveMediaBuffer } from "../media/store.js";
import { createDeferredCore } from "../shared/deferred.js";
import { createOpenClawCodingTools } from "./agent-tools.js";
import { createOpenClawTools } from "./openclaw-tools.js";
import { applyNodesToolWorkspaceGuard } from "./openclaw-tools.registration.js";
import { createHostSandboxFsBridge } from "./test-helpers/host-sandbox-fs-bridge.js";
import { loadMediaToolReferences } from "./tools/media-tool-shared.js";

vi.mock("./openclaw-plugin-tools.js", () => ({
  resolveOpenClawPluginToolsForOptions: () => [],
}));

const tempDirs = useAutoCleanupTempDirTracker(afterEach);
afterEach(() => vi.unstubAllEnvs());
const png = Buffer.from(
""")
        command = ["git", "apply", str(ROOT / "scripts/media-state-close.patch")]
        subprocess.run(command, cwd=self.cwd, check=True)
        patched = path.read_text()
        self.assertIn('import { closeOpenClawStateDatabaseAsync }', patched)
        hook = patched[patched.index("const tempDirs ="):patched.index("afterEach(() => vi.unstub")]
        probe = """
const assert = require("node:assert/strict");
const order = [];
let close;
let run;
function afterEach(cb) { run = cb; }
function useAutoCleanupTempDirTracker(register) { register(() => order.push("cleanup")); }
function closeOpenClawStateDatabaseAsync() {
  return new Promise(resolve => { close = () => { order.push("closed"); resolve(); }; });
}
""" + hook + """
(async () => {
  const pending = run();
  assert.deepEqual(order, []);
  close();
  await pending;
  assert.deepEqual(order, ["closed", "cleanup"]);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
        subprocess.run(["node", "-e", probe], cwd=self.cwd, check=True, timeout=10)
        self.assertNotEqual(subprocess.run(command, cwd=self.cwd, capture_output=True).returncode, 0)

    def test_pinned_core_for_plan_and_workers(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertIn("UPSTREAM_SHA: b93f6a2acf78c6d9ade22814545d6303f463cdae", workflow)
        self.assertEqual(workflow.count("ref: ${{ env.UPSTREAM_SHA }}"), 2)
        self.assertIn("2026.12.27", workflow)

    def test_resolver_collects_output_until_close(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertIn("if: startsWith(matrix.task, 'test-extensions-')", workflow)
        self.assertIn('git apply "$RUNNER_TEMP/audit/scripts/onepassword-resolver-close.patch"', workflow)
        path = self.cwd / "extensions/onepassword/src/secret-ref-resolver.test.ts"
        path.parent.mkdir(parents=True)
        source = """    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (chunk) => {
      stdout += chunk;
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk;
    });
    child.on("error", reject);
    child.on("exit", (code) => {
      resolve({ stdout, stderr, code });
    });
    child.stdin.end(
    );
"""
        path.write_text(source)
        command = ["git", "apply", str(ROOT / "scripts/onepassword-resolver-close.patch")]
        subprocess.run(command, cwd=self.cwd, check=True)
        patched = path.read_text()
        self.assertEqual(patched, source.replace('child.on("exit"', 'child.on("close"'))
        self.assertNotEqual(subprocess.run(command, cwd=self.cwd, capture_output=True).returncode, 0)

        # A child can exit before its stdout has drained. Hold the pipe open
        # across exit to exercise both successful and failing commands.
        probe = """
const { spawn } = require('node:child_process');
const assert = require('node:assert/strict');
function run(code) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, ['-e',
      'console.log(JSON.stringify({ok:true})); process.exitCode=' + code]);
""" + patched + """
    child.stdout.pause();
  });
}
(async () => {
  for (const code of [0, 23]) {
    const result = await run(code);
    assert.equal(result.code, code);
    assert.equal(result.stderr, '');
    assert.deepEqual(JSON.parse(result.stdout), {ok:true});
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
        subprocess.run(["node", "-e", probe], cwd=self.cwd, timeout=10, check=True)

    def test_gateway_patch_changes_only_the_mock_stream_wait(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertIn("if: matrix.task == 'test-agentic-5' || matrix.task == 'test-solo-gateway'", workflow)
        self.assertIn('git apply "$RUNNER_TEMP/audit/scripts/gateway-stream-wait.patch"', workflow)
        path = self.cwd / "src/gateway/server.participation-role-transitions.test.ts"
        path.parent.mkdir(parents=True)
        snippet = """        const release = createDeferred();
        await startHeld(fixture, signal, "invited", claimedKey, claimed);
        try {
          await until(() => replies.held(claimed), "provider is streaming the claimed send");
          const dispatch = chatDispatch.startChatDispatch;
          using delayed = vi
            .spyOn(chatDispatch, "startChatDispatch")
"""
        before = "\n" * 100 + snippet + "\n"
        path.write_text(before)
        patch = ROOT / "scripts/gateway-stream-wait.patch"
        command = ["git", "apply", str(patch)]
        subprocess.run(command, cwd=self.cwd, check=True)
        original = 'await until(() => replies.held(claimed), "provider is streaming the claimed send");'
        changed = ('await vi.waitFor(\n'
                   '            () => expect(replies.held(claimed), "provider is streaming the claimed send").toBe(true),\n'
                   '            { timeout: 30_000 },\n'
                   '          );')
        self.assertEqual(path.read_text(), before.replace(original, changed))
        drift = before.replace("replies.held(claimed)", "replies.held(other)")
        path.write_text(drift)
        self.assertNotEqual(subprocess.run(command, cwd=self.cwd, capture_output=True).returncode, 0)
        self.assertEqual(path.read_text(), drift)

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
                    for stage in ("preflight", "typecheck", "policy")]
        expected.extend(["format:check", "lint --only=extensions --only=scripts --threads=1"])
        expected.extend(
            "exec node --import ./scripts/tsx.mjs scripts/run-oxlint-shards.mts "
            f"--only=core --split-core --core-stripe={i}/5 --threads=1"
            for i in range(1, 6)
        )
        isolated = {
            (0, 14): ("src/tui/tui-console-pty.e2e.test.ts", "keeps subsystem warnings off a remote terminal"),
            (2, 4): ("src/gateway/server-close.audit-export.test.ts",
                     "exports settled audit rows and zero backlog when the Gateway closes"),
            (2, 5): ("src/gateway/server.participation-role-transitions.test.ts",
                     "applies membership removal to preparing and streaming sends after switching to invited"),
            (3, 4): ("extensions/tlon/src/monitor/index.test.ts",
                     "delivers the selected model prefix through the shared dispatcher"),
        }
        for i, count in enumerate([16, 10, 24, 8] + [1] * 9):
            command = f"test test/vitest/vitest.{i}.config.ts"
            for part in range(1, count + 1):
                call = command + (f" --shard={part}/{count}" if count > 1 else "")
                if (i, part) in isolated:
                    path, title = isolated[i, part]
                    expected.append(f"test {path} -t {title}")
                    call += f" -t ^(?!.*{title})"
                expected.append(call)
        self.assertCountEqual(self.calls.read_text().splitlines(), expected)

    def test_agentic_limits_memory_pressure(self):
        self.assertEqual(self.invoke("test-agentic-1").returncode, 0)
        self.assertIn("--max-old-space-size=6144 2", (self.cwd / "limits").read_text())

    def test_isolated_cases_are_required(self):
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        self.assertNotIn("continue-on-error", workflow)
        self.assertNotIn("sed -i", workflow)
        for task in ("test-solo-audit", "test-solo-tlon", "test-solo-terminal", "test-solo-gateway"):
            self.assertEqual(self.invoke(task, 23).returncode, 23)

    def test_extension_worker_limit(self):
        self.assertEqual(self.invoke("test-extensions-5").returncode, 0)
        self.assertEqual((self.cwd / "limits").read_text().split()[-1], "2")

    def test_terminal_heavy_shard_runs_serially(self):
        self.assertEqual(self.invoke("test-core-runtime-7").returncode, 0)
        self.assertEqual((self.cwd / "limits").read_text().split()[-1], "1")

    @unittest.skipUnless(shutil.which("npm"), "Node toolchain test needs npm")
    def test_runtime_uses_private_node(self):
        self.assertEqual(self.invoke("test-core-runtime-16").returncode, 0)
        self.assertEqual((self.cwd / "limits").read_text().split()[-1], "2")
        workflow = (ROOT / ".github/workflows/verify-upstream-ha17.yml").read_text()
        section = workflow.split("      - name: Use a private Node path", 1)[1]
        script = section.split("run: |", 1)[1].split("      - name:", 1)[0]
        paths = self.cwd / "github_path"
        env = dict(os.environ, HOME=str(self.cwd), GITHUB_PATH=str(paths))
        subprocess.run(["bash", "-ec", script], env=env, check=True)
        private = Path(paths.read_text().strip())
        self.assertEqual(private.stat().st_mode & 0o077, 0)
        fake = self.cwd / "npm"
        fake.write_text("#!/bin/sh\nexit 9\n")
        fake.chmod(0o755)
        env["PATH"] = f"{self.cwd}:{env['PATH']}"
        version = subprocess.check_output(
            [private / "node", "-e", (
                'const bin = require("node:path").dirname(process.execPath);'
                'const npm = require("node:fs").existsSync(bin + "/npm") ? bin + "/npm" : "npm";'
                'process.stdout.write(require("node:child_process").execFileSync(npm, ["-v"]));'
            )], env=env, text=True)
        self.assertEqual(version, subprocess.check_output(["npm", "-v"], text=True))

    def test_invalid_selection_never_runs_full_suite(self):
        for task in ("test-core-runtime-17", "unknown", "check-other", "check-lint-core-6"):
            self.assertNotEqual(self.invoke(task).returncode, 0)
        for value in ("[]", "Array(13).fill({name:'a',config:'test/vitest/vitest.a.config.ts'})",
                      "[{name:'a',config:'../outside'}]"):
            self.manifest.write_text("export const fullSuiteVitestShards = " + value)
            self.assertNotEqual(self.invoke("plan").returncode, 0)
            self.assertNotEqual(self.invoke("test-core-runtime-1").returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_check_and_test_preserve_failures(self):
        for task in ("check-lint", "check-format", "check-lint-core-3", "test-core-runtime-2"):
            self.assertEqual(self.invoke(task, 23).returncode, 23)
