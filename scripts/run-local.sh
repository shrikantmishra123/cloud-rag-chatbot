#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements-local.txt
exec .venv/bin/streamlit run local_app.py --server.address 127.0.0.1 --server.port "${PORT:-8502}" --server.maxUploadSize 10 --server.headless true --browser.gatherUsageStats false