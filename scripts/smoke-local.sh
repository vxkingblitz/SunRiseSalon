#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 || "$1" != --project || ! "$2" =~ ^[a-z0-9][a-z0-9-]*$ ]]; then
  echo 'Usage: smoke-local.sh --project <compose-project>' >&2
  exit 2
fi
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
export UV_NO_SYNC=1
command -v uv >/dev/null || { echo 'NOT RUN: uv is missing' >&2; exit 1; }
exec uv run --project "$ROOT/backend/services/salon" python "$ROOT/scripts/smoke_local.py" "$2"
