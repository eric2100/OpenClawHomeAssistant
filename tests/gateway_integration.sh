#!/usr/bin/env bash
set -euo pipefail

platform=${1:?Docker platform required}
suite=${2:?Path to baseline add-on build context required}
scratch=$(mktemp -d)
container=
cleanup() {
  local status=$?
  if [[ -n "$container" ]]; then
    if (( status != 0 )); then docker logs --tail 200 "$container" >&2 || true; fi
    docker rm -f "$container" >/dev/null || true
  fi
  if [[ -d "$scratch" ]]; then
    sudo rm -rf -- "$scratch"
  fi
}
trap cleanup EXIT

start() {
  local image=$1 scenario=$2
  shift 2
  container=$(docker run --detach --network none --platform "$platform" \
    --mount "type=bind,source=$scratch/$scenario/config,target=/config" \
    --mount "type=bind,source=$scratch/$scenario/data,target=/data" \
    "$@" "$image")
}

stop() {
  docker stop --time 30 "$container" >/dev/null
  docker rm "$container" >/dev/null
  container=
}

wait_for() {
  for attempt in {1..60}; do
    if "$@" >/dev/null 2>&1; then return 0; fi
    if [[ "$(docker inspect -f '{{.State.Running}}' "$container")" != true ]]; then
      break
    fi
    sleep 2
  done
  printf 'Timed out waiting for %s\n' "$*" >&2
  "$@" || true
  return 1
}

healthy() {
  docker exec "$container" curl --fail --silent --max-time 3 http://127.0.0.1:18789/healthz
}

ingress_status() {
  docker exec "$container" curl --silent --show-error --max-time 3 \
    --output /dev/null --write-out '%{http_code}' http://127.0.0.1:48099/
}

ingress_pending() {
  [[ "$(ingress_status)" == 503 ]]
}

ingress_pid() {
  docker exec "$container" cat /var/run/openclaw-nginx.pid
}

disk_status() {
  local url=http://127.0.0.1:48099/disk-status.json
  docker exec "$container" curl --fail --silent --max-time 3 "$url" |
    jq -e '.total_bytes > 0 and .available_bytes >= 0 and .percent >= 0 and .sampled_at > 0' &&
    docker exec "$container" curl --fail --silent --max-time 3 --head "$url" |
    grep -i '^Cache-Control: no-store' >/dev/null
}

diagnostics() {
  docker exec "$container" curl --fail --silent --max-time 3 \
    http://127.0.0.1:48099/diagnostics-status.json
}

diagnostics_ready() {
  diagnostics | jq -e '
    .gateway.state == "ok" and .gateway.last_success_at > 0
    and .telegram.state == "waiting" and .telegram.last_success_at == null'
}

diagnostics_cron_success() {
  diagnostics | jq -e '.cron.last_success_at > 0'
}

cli() {
  docker exec -e HOME=/config -e XDG_CONFIG_HOME=/config "$container" openclaw "$@"
}

skill_pack_ready() {
  cli skills list --json | jq -e '
    [.skills[] | select(.eligible and (.disabled | not)) | .name] as $names |
    ["ha-smart-manager", "taiwan-stock-analyst", "system-security-guardian",
     "bus-operation-assistant", "github-auto-maintainer", "humanize-zh-tw",
     "donghua-tracker", "vietnamese-southern-translator", "podcast-smart-player"] -
    $names | length == 0'
}

official_skill_definitions_present() {
  cli skills list --json | jq -e '
    [.skills[].name] as $names |
    ["mcporter", "github", "coding-agent", "healthcheck", "summarize", "blogwatcher",
     "gog", "skill-creator", "openai-whisper", "tmux", "nano-pdf", "weather"] -
    $names | length == 0'
}

job_exists() {
  cli cron list --all --json | jq -e --arg name "$1" '.jobs | any(.name == $name)'
}

scheduled_command_ran() {
  docker exec "$container" grep -xc 'scheduler-ok' /config/clawd/ci-schedule-marker | grep -qx 1
}

check_sqlite() {
  docker exec -i "$container" python3 - <<'PY'
import sqlite3
from contextlib import closing
from pathlib import Path

root = Path("/config/.openclaw")
checked = 0
for path in root.rglob("*"):
    if path.relative_to(root).parts[0] == "tmp":
        continue
    if not path.is_file() or path.suffix not in (".db", ".sqlite", ".sqlite3"):
        continue
    with path.open("rb") as db:
        if db.read(16) != b"SQLite format 3\x00":
            continue
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as db:
        assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)], path
        checked += 1
assert checked, "Gateway did not produce a SQLite database under its state directory"
print(f"Verified {checked} OpenClaw SQLite database(s)")
PY
}

for scenario in fresh upgrade; do
  mkdir -p "$scratch/$scenario/"{config,data}
  cat >"$scratch/$scenario/data/options.json" <<'JSON'
{
  "timezone": "Asia/Taipei",
  "access_mode": "local_only",
  "gateway_mode": "local",
  "gateway_port": 18789,
  "enable_terminal": false,
  "enable_openai_api": false,
  "auto_configure_mcp": false,
  "ha_health_sensors": false
}
JSON
done

echo '::group::Fresh candidate install'
start openclaw-candidate fresh
wait_for healthy
printf "Python" | docker exec -i "$container" oc-smart plan | grep -F "openai/gpt-6.3-astra"
docker exec "$container" oc-smart stats
docker exec "$container" openclaw agent exec --help | grep -F -- "--fallback" >/dev/null
wait_for disk_status
wait_for diagnostics_ready
wait_for skill_pack_ready
wait_for official_skill_definitions_present
# Validate the native per-skill setting with a disposable configuration.
cli config set 'skills.entries.ha-smart-manager.enabled' false >/dev/null
disabled_skill() {
  cli skills list --json | jq -e '.skills | any(.name == "ha-smart-manager" and .disabled)'
}
wait_for disabled_skill
# Drain the whole docker exec stream so a match cannot trigger SIGPIPE.
docker exec "$container" curl --fail --silent --max-time 3 \
  http://127.0.0.1:48099/diagnostics.html | grep -F '健康與診斷' >/dev/null
docker exec "$container" curl --fail --silent --max-time 3 --head \
  http://127.0.0.1:48099/diagnostics-status.json | grep -i '^Cache-Control: no-store' >/dev/null
docker exec "$container" jq -e '.gateway.auth.mode == "token" and (.gateway.auth.token | length > 20)' \
  /config/.openclaw/openclaw.json >/dev/null
stop
echo '::endgroup::'

echo '::group::Create state with the previous stable 0.5.99 add-on'
arch=amd64
if [[ "$platform" == linux/arm64 ]]; then arch=aarch64; fi
docker buildx build --load --platform "$platform" --tag openclaw-previous \
  --build-arg "BUILD_FROM=ghcr.io/home-assistant/$arch-base-debian:bookworm" \
  --build-arg BUILD_VERSION=0.5.99 "$suite"
start openclaw-previous upgrade
wait_for healthy
cli cron add --name ci-legacy-job --every 1d --system-event 'CI legacy schedule' --session main >/dev/null
wait_for job_exists ci-legacy-job
docker exec "$container" bash -ec '
  printf "用於相容性測試的假資料\n" > /config/clawd/MEMORY.md
  mkdir -p /config/.openclaw/skills/ci-fixture /config/.openclaw/skills/ha-smart-manager
  printf "%s\n" "---" "name: ha-smart-manager" "description: CI preserved user skill" "---" > /config/.openclaw/skills/ha-smart-manager/SKILL.md
  printf "%s\n" "---" "name: ci-fixture" "description: Test fixture" "---" > /config/.openclaw/skills/ci-fixture/SKILL.md
'
stop
echo '::endgroup::'

echo '::group::Upgrade, run an offline scheduled command, and restart'
# Pause inside the real upgrade guard, immediately before it writes the archive.
start openclaw-candidate upgrade \
  --mount "type=bind,source=$PWD/tests/pause_upgrade_archive.py,target=/oc_upgrade.py,readonly" \
  --mount "type=bind,source=$PWD/openclaw_assistant/oc_upgrade.py,target=/ci_oc_upgrade.py,readonly"
wait_for docker exec "$container" test -f /data/upgrade-archive-pending
wait_for ingress_pending
startup_ingress_pid=$(ingress_pid)
docker exec "$container" touch /data/continue-upgrade-archive
wait_for healthy
wait_for disk_status
[[ "$(ingress_pid)" == "$startup_ingress_pid" ]]
wait_for job_exists ci-legacy-job
wait_for skill_pack_ready
docker exec "$container" grep -qxF 'description: CI preserved user skill' /config/.openclaw/skills/ha-smart-manager/SKILL.md
docker exec "$container" grep -qxF '用於相容性測試的假資料' /config/clawd/MEMORY.md
docker exec "$container" grep -qxF 'name: ci-fixture' /config/.openclaw/skills/ci-fixture/SKILL.md
cli cron add --name ci-run-after-upgrade --at 10s --keep-after-run --no-deliver \
  --command "printf 'scheduler-ok\\n' >> /config/clawd/ci-schedule-marker" >/dev/null
wait_for scheduled_command_ran
wait_for diagnostics_cron_success
check_sqlite

docker restart --time 30 "$container" >/dev/null
wait_for healthy
wait_for job_exists ci-legacy-job
wait_for job_exists ci-run-after-upgrade
wait_for skill_pack_ready
docker exec "$container" grep -qxF 'description: CI preserved user skill' /config/.openclaw/skills/ha-smart-manager/SKILL.md
docker exec "$container" test -f /config/clawd/MEMORY.md
scheduled_command_ran
check_sqlite

# Stop scheduling on the actual listening Gateway, leaving PID 1 and nginx alive.
gateway_pid() {
  docker exec "$container" ss -H -ltnp 'sport = :18789' | \
    sed -n 's/.*pid=\([0-9]*\).*/\1/p' | sort -u
}
recovered_gateway() {
  healthy && [[ "$(gateway_pid)" != "$old_pid" ]]
}
old_pid=$(gateway_pid)
[[ "$old_pid" =~ ^[0-9]+$ ]]
docker exec "$container" kill -STOP "$old_pid"
wait_for recovered_gateway
wait_for job_exists ci-legacy-job
old_pid=$(gateway_pid)
docker exec "$container" kill -KILL "$old_pid"
wait_for recovered_gateway
wait_for job_exists ci-legacy-job
check_sqlite
# Real nginx loss must leave the Supervisor watchdog's TCP port closed.
docker exec "$container" kill -TERM "$(ingress_pid)"
wait_for docker exec "$container" bash -c '! timeout 2 bash -c ">/dev/tcp/127.0.0.1/48099"'
stop
echo '::endgroup::'

echo '::group::Restore the pre-upgrade archive and run the previous stable add-on'
docker run --rm --network none --platform "$platform" --entrypoint bash \
  --mount "type=bind,source=$scratch/upgrade/config,target=/config" \
  openclaw-candidate -euc '
    backup_dir=/config/.openclaw/upgrade-backups
    archive=$(jq -er .archive "$backup_dir/transition.json")
    checksum=$(jq -er .sha256 "$backup_dir/transition.json")
    printf "%s  %s\n" "$checksum" "$backup_dir/$archive" | sha256sum --check -
    mv /config/.openclaw /config/.openclaw-after-upgrade
    mkdir -m 700 /config/.openclaw
    tar -xzf "/config/.openclaw-after-upgrade/upgrade-backups/$archive" -C /config/.openclaw
  '
start openclaw-previous upgrade
wait_for healthy
wait_for job_exists ci-legacy-job
if job_exists ci-run-after-upgrade; then
  echo "Post-upgrade schedule appeared in restored pre-upgrade storage" >&2
  exit 1
fi
check_sqlite
stop
echo '::endgroup::'
