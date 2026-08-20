#!/usr/bin/env bash
cd "$(dirname "$0")"
if ! PYTHONPATH=src .venv/bin/python3 -c "import scheduler" 2>/dev/null; then
  rm -rf .venv
  python3 -m venv --system-site-packages .venv \
    && .venv/bin/pip install --quiet -r requirements.txt \
    || { echo "broken: could not build .venv — check python3-venv/pip/network, then retry"; exit 1; }
fi
PYTHONPATH=src .venv/bin/python3 -m scheduler "$@"
