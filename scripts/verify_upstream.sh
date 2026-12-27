#!/usr/bin/env bash
# Run from the pinned OpenClaw checkout, without any HA configuration.
set -euo pipefail

case "${1:-}" in
  check-preflight|check-typecheck|check-lint|check-policy)
    export GOMAXPROCS=2 GOMEMLIMIT=5GiB RAYON_NUM_THREADS=2 OPENCLAW_OXLINT_SHARDS_SERIAL=1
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
const task = process.argv[2];
if (task === "plan") {
  console.log(JSON.stringify({task: ["check-preflight", "check-typecheck", "check-lint", "check-policy", ...tasks.keys()]}));
} else {
  if (!tasks.has(task)) throw new Error("Unknown audit task");
  console.log(tasks.get(task).join("\n"));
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
if [[ $1 == test-agentic-* || $1 == test-core-runtime-* ]]; then
  export OPENCLAW_VITEST_MAX_WORKERS=2
fi
printf 'Selected %s\n' "${args[@]}"
exec pnpm test "${args[@]}"
