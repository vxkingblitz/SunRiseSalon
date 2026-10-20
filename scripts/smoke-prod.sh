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
    if [[ -n "$input" ]]; then
      {
        printf '%s\n' "${probe_prefix:-}"
        while IFS= read -r source_line || [[ -n "$source_line" ]]; do
          printf '%s\n' "$source_line"
        done < "$input"
      } | docker "$@" 2>&1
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
    else
      read_status=$?
      [[ -z "$line" ]] || output+="$line"
      break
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
for service in postgres redis identity-migrate salon-migrate identity salon worker frontend proxy prometheus grafana; do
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
  case "$service" in
    proxy)
      mapfile -t publications <<< "$ports"
      [[ ${#publications[@]} == 2 ]] || fail 'unexpected proxy port publication'
      for publication in "${publications[@]}"; do
        [[ "$publication" =~ ^(80|443)/tcp\ -\>\ 127\.0\.0\.1:[0-9]+$ ]] || fail 'proxy publication is not loopback-only'
      done
      [[ "$ports" == *'80/tcp -> '* && "$ports" == *'443/tcp -> '* ]] || fail 'proxy HTTP/HTTPS publication missing'
      https_port=${ports##*443/tcp -> 127.0.0.1:}
      https_port=${https_port%%$'\n'*}
      [[ "$https_port" =~ ^[0-9]+$ ]] || fail 'invalid HTTPS port'
      ;;
    prometheus) [[ "$ports" =~ ^9090/tcp\ -\>\ 127\.0\.0\.1:[0-9]+$ ]] || fail 'Prometheus publication is not loopback-only' ;;
    grafana) [[ "$ports" =~ ^3000/tcp\ -\>\ 127\.0\.0\.1:[0-9]+$ ]] || fail 'Grafana publication is not loopback-only' ;;
    *) [[ -z "$ports" ]] || fail "$service exposes an internal port" ;;
  esac
  if [[ "$service" == postgres ]]; then
    volume=$(docker_bounded '' inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$id") || fail 'volume unavailable'
    actual=$(docker_bounded '' volume inspect --format '{{index .Labels "com.docker.compose.project"}}/{{index .Labels "com.docker.compose.volume"}}' "$volume") || fail 'volume labels unavailable'
    [[ "$actual" == "$project/postgres_data" ]] || fail 'foreign data volume'
  fi
done
for volume_name in proxy_certs prometheus_data grafana_data; do
  case "$volume_name" in
    proxy_certs) volume_service=proxy; destination=/etc/nginx/certs ;;
    prometheus_data) volume_service=prometheus; destination=/prometheus ;;
    grafana_data) volume_service=grafana; destination=/var/lib/grafana ;;
  esac
  volume_id=$(docker_bounded '' compose "${compose[@]}" ps -q "$volume_service") || fail 'volume service missing'
  volume=$(docker_bounded '' inspect --format "{{range .Mounts}}{{if eq .Destination \"$destination\"}}{{.Name}}{{end}}{{end}}" "$volume_id") || fail 'volume unavailable'
  actual=$(docker_bounded '' volume inspect --format '{{index .Labels "com.docker.compose.project"}}/{{index .Labels "com.docker.compose.volume"}}' "$volume") || fail 'volume labels unavailable'
  [[ "$actual" == "$project/$volume_name" ]] || fail 'foreign monitoring/certificate volume'
done
for service in identity salon; do
  output=$(docker_bounded "$ROOT/scripts/probe_database.py" compose "${compose[@]}" exec -T "$service" python -) || fail "$service database probe failed (details withheld)"
  printf '%s\n' "$output"
done
output=$(docker_bounded "$ROOT/scripts/probe_http.py" compose "${compose[@]}" exec -T salon python -) || fail 'HTTP probe failed'
printf '%s\n' "$output"
output=$(docker_bounded "$ROOT/scripts/probe_worker.py" compose "${compose[@]}" exec -T worker python -) || fail 'addressed worker probe failed'
printf '%s\n' "$output"
certificate=$(docker_bounded '' compose "${compose[@]}" exec -T proxy openssl base64 -A -in /etc/nginx/certs/localhost.crt) || fail 'certificate unavailable'
[[ "$certificate" =~ ^[A-Za-z0-9+/=]+$ ]] || fail 'invalid certificate encoding'
probe_prefix="import base64; config = {'certificate': base64.b64decode('$certificate').decode(), 'https_port': '$https_port'}"
output=$(docker_bounded "$ROOT/scripts/probe_tls.py" compose "${compose[@]}" exec -T salon python -) || fail 'trusted HTTPS probe failed'
printf '%s\n' "$output"
password64=$(docker_bounded '' compose "${compose[@]}" exec -T grafana sh -c 'printf %s "$GF_SECURITY_ADMIN_PASSWORD" | base64 | tr -d "\n"') || fail 'monitoring credentials unavailable'
[[ "$password64" =~ ^[A-Za-z0-9+/=]+$ ]] || fail 'invalid credential encoding'
probe_prefix="import base64; config = {'grafana_password': base64.b64decode('$password64').decode()}"
output=$(docker_bounded "$ROOT/scripts/probe_monitoring.py" compose "${compose[@]}" exec -T salon python -) || fail 'monitoring probe failed (details withheld)'
unset password64 probe_prefix
printf '%s\n' "$output"
printf 'PASS smoke-prod | project=%s | runtime probes only | elapsed=%ss\n' "$project" "$((119 - deadline + SECONDS))"
