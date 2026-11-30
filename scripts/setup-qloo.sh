#!/bin/bash
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export QLOO_ENV_FILE="$PROJECT_ROOT/.env.local"

command -v python3 >/dev/null 2>&1 || {
  echo 'Python 3 is required to run this script.' >&2
  exit 1
}

python3 "$PROJECT_ROOT/scripts/setup_qloo.py"
