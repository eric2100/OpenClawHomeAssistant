#!/usr/bin/env bash
# Run from the pinned OpenClaw checkout, without any HA configuration.
set -euo pipefail

case "${1:-}" in
  check)
    # Leave CPU and memory headroom for the hosted runner during typecheck/lint.
    export GOMAXPROCS=2 GOMEMLIMIT=8GiB RAYON_NUM_THREADS=2
    exec pnpm check --timed
    ;;
  test-[1-4]) group=${1#test-} ;;
  *) echo "Expected check or test-1 through test-4" >&2; exit 2 ;;
esac

# Use the same aggregate configs as the upstream CI-mode full suite.
# Capture Node's status before mapfile. Empty arguments would run ALL tests.
selection=$(node --input-type=module - "$group" <<'JS'
import { fullSuiteVitestShards } from "./test/vitest/vitest.test-shards.mjs";
const configs = fullSuiteVitestShards.map(shard => shard.config);
if (configs.length < 4 || new Set(configs).size !== configs.length ||
    configs.some(path => !/^test\/vitest\/vitest\.[\w.-]+\.config\.ts$/.test(path))) {
  throw new Error("Invalid or duplicate upstream test configurations");
}
const group = Number(process.argv[2]);
console.log(configs.filter((_, i) => i % 4 === group - 1).join("\n"));
JS
)
: "${selection:?No test configurations selected}"
mapfile -t configs <<< "$selection"
printf 'Selected %s\n' "${configs[@]}"
exec pnpm test "${configs[@]}"
