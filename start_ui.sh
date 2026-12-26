#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
    PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PY_CMD="python"
else
    echo "Error: Python 3 not found on PATH. Install Python 3.10+ and try again." >&2
    exit 1
fi

echo "Starting Guideline RAG Web UI..."
exec "$PY_CMD" ui.py "$@"
