#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 || "$1" != --project || ! "$2" =~ ^[a-z0-9][a-z0-9-]*$ ]]; then
  echo 'Usage: smoke-prod.sh --project <compose-project>' >&2
  exit 2
fi
ROOT=$(cd -- "${BASH_SOURCE[0]%/*}/.." && pwd)
project=$2
deadline=$((SECONDS + 119))
fail() { echo "FAIL smoke-prod | project=$project | $*" >&2; exit 1; }
command -v docker >/dev/null || fail 'NOT RUN: Docker CLI missing'
# A Bash coprocess provides a single shared deadline even for a stalled Docker
# client. Python/Node/timeout/jq are not required on the host.
docker_bounded() {
  local input=$1 remaining pid read_fd line read_status output=''
  shift
  remaining=$((deadline - SECONDS))
  ((remaining > 0)) || return 1
  coproc REQUEST {
    if [[ -n "$input" ]]; then exec docker "$@" < "$input" 2>&1
    else exec docker "$@" 2>&1
    fi
  }
  pid=$REQUEST_PID
  exec {read_fd}<&"${REQUEST[0]}"
  while :; do
    remaining=$((deadline - SECONDS))
    if ((remaining <= 0)); then read_status=142; break; fi
    if IFS= read -r -t "$remaining" -u "$read_fd" line; then
      output+="$line"$'\n'
    else read_status=$?; break
    fi
  done
  exec {read_fd}<&-
  if ((read_status > 128)); then
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    return 1
  fi
  wait "$pid" || return 1
  printf '%s' "$output"
}
compose=(-p "$project" -f "$ROOT/compose.prod.yaml")
for service in postgres redis identity-migrate salon-migrate identity salon worker frontend; do
  id=$(docker_bounded '' compose "${compose[@]}" ps -a -q "$service") || fail "cannot select $service"
  [[ -n "$id" && "$id" != *$'\n'* ]] || fail "missing/ambiguous $service"
  actual=$(docker_bounded '' inspect --format '{{index .Config.Labels "com.docker.compose.project"}}/{{index .Config.Labels "com.docker.compose.service"}}' "$id") || fail 'labels unavailable'
  [[ "$actual" == "$project/$service" ]] || fail 'target labels do not match'
  if [[ "$service" == *-migrate ]]; then
    state=$(docker_bounded '' inspect --format '{{.State.Status}}/{{.State.ExitCode}}' "$id") || fail 'migration state unavailable'
    [[ "$state" == exited/0 ]] || fail "$service did not complete"
  else
    state=$(docker_bounded '' inspect --format '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$id") || fail 'health unavailable'
    [[ "$state" == running/healthy ]] || fail "$service is not healthy"
  fi
  ports=$(docker_bounded '' port "$id") || fail 'ports unavailable'
  if [[ "$service" == frontend ]]; then
    [[ "$ports" =~ ^80/tcp\ -\>\ 127\.0\.0\.1:[0-9]+$ ]] || fail 'frontend publication is not loopback-only'
  else
    [[ -z "$ports" ]] || fail "$service exposes an internal port"
  fi
  if [[ "$service" == postgres ]]; then
    volume=$(docker_bounded '' inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$id") || fail 'volume unavailable'
    actual=$(docker_bounded '' volume inspect --format '{{index .Labels "com.docker.compose.project"}}/{{index .Labels "com.docker.compose.volume"}}' "$volume") || fail 'volume labels unavailable'
    [[ "$actual" == "$project/postgres_data" ]] || fail 'foreign data volume'
  fi
done
for service in identity salon; do
  output=$(docker_bounded "$ROOT/scripts/probe_database.py" compose "${compose[@]}" exec -T "$service" python -) || fail "$service database probe failed (details withheld)"
  printf '%s\n' "$output"
done
output=$(docker_bounded "$ROOT/scripts/probe_http.py" compose "${compose[@]}" exec -T salon python -) || fail 'HTTP probe failed'
printf '%s\n' "$output"
output=$(docker_bounded "$ROOT/scripts/probe_worker.py" compose "${compose[@]}" exec -T worker python -) || fail 'addressed worker probe failed'
printf '%s\n' "$output"
printf 'PASS smoke-prod | project=%s | runtime probes only | elapsed=%ss\n' "$project" "$((119 - deadline + SECONDS))"
