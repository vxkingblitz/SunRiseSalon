#!/usr/bin/env bash
set -uo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
export UV_NO_SYNC=1
result=0
run_check() {
  local directory=$1 tool=$2
  shift 2
  local command="$*" reason=''
  if ! command -v "$tool" >/dev/null 2>&1; then
    reason="missing tool: $tool"
  elif [[ "$tool" == uv && ! -x "$directory/.venv/bin/python" ]]; then
    reason='missing locked Python environment; run uv sync --locked first'
  elif [[ "$tool" == npm && ! -d "$directory/node_modules" ]]; then
    reason='missing node_modules; run npm ci first'
  fi
  if [[ -n "$reason" ]]; then
    printf 'NOT RUN | %s | %s | %s\n' "$command" "$directory" "$reason"
    result=1
  elif (cd -- "$directory" && "$@"); then
    printf 'PASS | %s | %s\n' "$command" "$directory"
  else
    printf 'FAIL | %s | %s | command failed\n' "$command" "$directory"
    result=1
  fi
}
for service in identity salon; do
  directory="$ROOT/backend/services/$service"
  run_check "$directory" uv uv run pytest
  run_check "$directory" uv uv run ruff check .
  run_check "$directory" uv uv run ruff format --check .
  run_check "$directory" uv uv run mypy app
done
run_check "$ROOT/frontend" npm npm run lint
run_check "$ROOT/frontend" npm npm run test -- --run
run_check "$ROOT/frontend" npm npm run build
exit "$result"
