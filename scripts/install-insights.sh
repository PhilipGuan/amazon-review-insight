#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f "pyproject.toml" || ! -f "requirements-insights.txt" ]]; then
  echo "ERROR: run this script from the amazon-review-insight repo root"
  echo "HINT: cd amazon-review-insight"
  exit 1
fi

if [[ ! -x ".venv/bin/python" ]]; then
  echo "ERROR: .venv not found"
  echo "HINT: ./scripts/install.sh"
  exit 1
fi

./.venv/bin/python -m pip install -U pip
./.venv/bin/python -m pip install -r requirements-insights.txt

echo ""
echo "OK: insights dependencies installed"
