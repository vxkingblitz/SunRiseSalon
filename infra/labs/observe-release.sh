#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
image=${1:?Supply the local image or pulled digest}
output=${2:?Supply the output directory}
: "${LAB_ENV_FILE:?Set LAB_ENV_FILE}"

cert="$(dirname -- "$LAB_ENV_FILE")/certs/localhost.crt"
port=$(sed -n 's/^PRODUCTION_HTTPS_PORT=//p' "$LAB_ENV_FILE")
url="https://localhost:$port/api/salon/health/ready"
mkdir -p "$output"
sample=$(mktemp "$output/.samples.XXXXXX")
: > "$output/requests.tsv"
probe() {
    local headers
    headers=$(curl --cacert "$cert" --silent --show-error --max-time 3 -o /dev/null -D - "$url") || {
        printf '000\t-\n'
        return
    }
    awk '/^HTTP\// {code=$2} tolower($1)=="x-app-version:" {sub(/\r$/, "", $2); version=$2}
        END {printf "%s\t%s\n", code, version}' <<< "$headers"
}
monitor() {
    while [[ -f $sample ]]; do
        probe
        sleep 0.1
    done
}
monitor >> "$output/requests.tsv" &
monitor_pid=$!
finish() {
    rm -f "$sample"
    wait "$monitor_pid"
}
trap finish EXIT
sleep 0.5
release_status=0
"$root/release.sh" "$image" > "$output/release.log" 2>&1 || release_status=$?
sleep 1
finish
trap - EXIT
sort "$output/requests.tsv" | uniq -c | tee "$output/summary.txt"
awk '$2 != 200 {exit 1} END {if (!NR) exit 1}' "$output/summary.txt"
if (( release_status != 0 )); then
    exit "$release_status"
fi
expected=$(docker image inspect "$image" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')
[[ $(probe) == $'200\t'"$expected" ]]
