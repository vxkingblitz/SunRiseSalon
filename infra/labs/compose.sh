#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
env_file=${LAB_ENV_FILE:?Set LAB_ENV_FILE to the absolute path of a generated lab .env}
[[ $env_file == /* ]]
project=$(sed -n 's/^LAB_PROJECT=//p' "$env_file")
[[ $project =~ ^sunrise-test-[a-z0-9][a-z0-9-]*$ ]] || {
    echo 'Expected a separate sunrise-test-* project in LAB_ENV_FILE' >&2
    exit 2
}

files=(-f "$root/compose.prod.yaml" -f "$root/infra/labs/compose.yaml")
if [[ ${LAB_DEFENSE:-0} == 1 ]]; then
    files+=(-f "$root/infra/labs/defense.yaml")
fi
exec docker compose --env-file "$env_file" --project-name "$project" "${files[@]}" "$@"
