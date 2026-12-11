#!/usr/bin/env bash
# Only track and signal the local Gateway process, never a CLI probe or a relay.

gateway_argv() {
  local program=${1%% *}
  case "${program##*/}" in
    openclaw-gateway) return 0 ;;
    openclaw) [[ "${2:-}:${3:-}" == gateway:run ]] ;;
    node|nodejs)
      case "${2:-}" in
        */openclaw|*/openclaw/openclaw.mjs) [[ "${3:-}:${4:-}" == gateway:run ]] ;;
        *) return 1 ;;
      esac
      ;;
    *) return 1 ;;
  esac
}

gateway_identity() {
  local pid=$1 stat
  local -a argv
  [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/cmdline" ]] || return 1
  mapfile -d '' -t argv < "/proc/$pid/cmdline" 2>/dev/null || return 1
  (( ${#argv[@]} > 0 )) && gateway_argv "${argv[@]}" || return 1
  stat=$(cat "/proc/$pid/stat" 2>/dev/null) || return 1
  cut -d ' ' -f 20 <<< "${stat##*) }"
}

gateway_should_recover() {
  local elapsed=$1 failures=$2 seen_healthy=$3
  if [[ "$seen_healthy" == true ]]; then
    (( failures >= 6 ))
  else
    (( failures >= 3 && elapsed >= 300 ))
  fi
}

stop_unresponsive_gateway() {
  local pid=$1 identity=$2
  [[ -n "$identity" && "$(gateway_identity "$pid")" == "$identity" ]] || return 1
  kill -TERM "$pid" 2>/dev/null || return 1
  for _ in {1..10}; do
    sleep 1
    [[ "$(gateway_identity "$pid")" == "$identity" ]] || return 0
  done
  kill -KILL "$pid" 2>/dev/null || true
}

gateway_listener() {
  ss -H -ltnp "sport = :$GATEWAY_INTERNAL_PORT" 2>/dev/null || true
}

find_gateway_daemon_pid() {
  local pid stat
  while IFS= read -r pid; do
    if gateway_identity "$pid" >/dev/null; then
      printf '%s\n' "$pid"
      return 0
    fi
  done < <(gateway_listener | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | sort -u)
  for stat in /proc/[0-9]*/cmdline; do
    pid=${stat#/proc/}
    pid=${pid%%/*}
    if gateway_identity "$pid" >/dev/null; then
      printf '%s\n' "$pid"
      return 0
    fi
  done
  return 1
}
