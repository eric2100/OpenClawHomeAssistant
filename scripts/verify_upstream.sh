#!/usr/bin/env bash
# Run from the pinned OpenClaw checkout, without any HA configuration.
set -euo pipefail

if [[ ${1:-} == check-* ]]; then
  export GOMAXPROCS=2 GOMEMLIMIT=5GiB RAYON_NUM_THREADS=2 OPENCLAW_OXLINT_SHARDS_SERIAL=1
fi
case "${1:-}" in
  check-format) exec pnpm format:check ;;
  # Keep the UI guards and stylelint in the upstream lint wrapper. Run the
  # five native core stripes separately so each has its own runner.
  check-lint) exec pnpm lint --only=extensions --only=scripts --threads=1 ;;
  check-lint-core-[1-5])
    exec pnpm exec node --import ./scripts/tsx.mjs scripts/run-oxlint-shards.mts \
      --only=core --split-core --core-stripe="${1##*-}/5" --threads=1
    ;;
  check-preflight|check-typecheck|check-policy)
    exec pnpm check --timed --stage "${1#check-}"
    ;;
  plan|test-*) ;;
  *) echo "Expected plan or a task from the audit matrix" >&2; exit 2 ;;
esac

# Plan and execute from the same pinned manifest. Never invoke pnpm with no target.
selection=$(node --input-type=module - "$1" <<'JS'
import { fullSuiteVitestShards as suites } from "./test/vitest/vitest.test-shards.mjs";
const parts = new Map([["core-runtime", 16], ["core-tooling", 10], ["agentic", 24], ["extensions", 8]]);
const tasks = new Map();
const configs = new Set();
for (const { name, config } of suites) {
  if (!/^[a-z][a-z0-9-]+$/.test(name) || typeof name !== "string" ||
      !/^test\/vitest\/vitest\.[\w.-]+\.config\.ts$/.test(config) || configs.has(config)) {
    throw new Error("Invalid or duplicate upstream test configuration");
  }
  configs.add(config);
  const count = parts.get(name) ?? 1;
  for (let i = 1; i <= count; i++) {
    const key = "test-" + name + "-" + i;
    if (tasks.has(key)) throw new Error("Duplicate upstream suite name");
    tasks.set(key, count === 1 ? [config] : [config, "--shard=" + i + "/" + count]);
  }
}
if (configs.size !== 13 || [...parts.keys()].some(name => !tasks.has("test-" + name + "-1"))) {
  throw new Error("Unexpected pinned upstream manifest");
}
// Run these cases in a fresh process. Use the same expression for both
// halves so the rest of each file still runs in its original shard.
const isolated = new Map();
function isolate(shard, name, path, title) {
  tasks.get(shard).push("-t", "^(?!.*" + title + ")");
  isolated.set("test-solo-" + name, [path, "-t", title]);
}
isolate("test-core-runtime-14", "terminal", "src/tui/tui-console-pty.e2e.test.ts",
  "keeps subsystem warnings off a remote terminal");
isolate("test-agentic-4", "audit", "src/gateway/server-close.audit-export.test.ts",
  "exports settled audit rows and zero backlog when the Gateway closes");
isolate("test-agentic-5", "gateway", "src/gateway/server.participation-role-transitions.test.ts",
  "applies membership removal to preparing and streaming sends after switching to invited");
isolate("test-extensions-4", "tlon", "extensions/tlon/src/monitor/index.test.ts",
  "delivers the selected model prefix through the shared dispatcher");
const task = process.argv[2];
if (task === "plan") {
  const coreLint = Array.from({ length: 5 }, (_, i) => "check-lint-core-" + (i + 1));
  const checks = ["check-preflight", "check-typecheck", "check-lint", "check-format", "check-policy"];
  console.log(JSON.stringify({task: [...isolated.keys(), ...checks, ...coreLint, ...tasks.keys()]}));
} else {
  const args = isolated.get(task) ?? tasks.get(task);
  if (!args) throw new Error("Unknown audit task");
  console.log(args.join("\n"));
}
JS
)
: "${selection:?No test configurations selected}"
if [[ $1 == plan ]]; then
  echo "$selection"
  exit 0
fi
mapfile -t args <<< "$selection"
# Limit concurrent workers while leaving room for Vitest's coordinator.
if [[ $1 == test-agentic-* ]]; then
  export NODE_OPTIONS="${NODE_OPTIONS:-} --max-old-space-size=6144"
fi
case "$1" in
  # Shard 7/16 of this pin contains the timing-sensitive TUI PTY tests.
  test-core-runtime-7) export OPENCLAW_VITEST_MAX_WORKERS=1 ;;
  test-agentic-*|test-core-runtime-*|test-extensions-*) export OPENCLAW_VITEST_MAX_WORKERS=2 ;;
esac
printf 'Selected %s\n' "${args[@]}"
exec pnpm test "${args[@]}"
