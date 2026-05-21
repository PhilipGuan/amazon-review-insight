#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f "pyproject.toml" || ! -f "requirements.txt" ]]; then
  echo "ERROR: run this script from the amazon-review-insight repo root"
  echo "HINT: cd amazon-review-insight"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required (>= 3.9)"
  exit 1
fi

if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)"; then
  echo "ERROR: python3 >= 3.9 is required"
  python3 -c "import sys; print(sys.version)"
  exit 1
fi

python3 -m venv .venv

./.venv/bin/python -m pip install -U pip
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m playwright install chromium

echo ""
echo "----- NEXT STEPS -----"
echo ""
echo "NEXT_CD=cd \"$ROOT\""
echo ""
echo "NEXT_VERIFY=PYTHONPATH=src ./.venv/bin/python -c \"import amazon_review_insight as a; print(a.__version__)\""
echo ""
echo "NEXT_RUN=PYTHONPATH=src ./.venv/bin/python -m amazon_review_insight run --url \"<amazon_url>\" --limit 100"
echo ""
echo "NEXT_INSTALL_INSIGHTS=./scripts/install-insights.sh"
echo ""
echo "NEXT_QUICK_INSIGHT_LATEST=PYTHONPATH=src ./.venv/bin/python -m amazon_review_insight quick-insight-latest"
