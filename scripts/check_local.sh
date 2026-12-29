#!/bin/sh
# Run the pinned host and dependency gates locally (macOS or Linux).
# This intentionally does not launch FreeCAD or install the addon.
set -eu
cd "$(dirname "$0")/.."

python_version=$(cat .python-version)

# Audit before installing or executing the runtime dependencies.
uvx --python "$python_version" --from 'pip-audit==2.10.0' pip-audit --require-hashes -r requirements.lock

if [ ! -d .venv ]; then
    uv venv .venv
fi
# Do not replace an existing environment or silently run against another Python.
uv run --no-project --offline --python .venv python -c '
import sys
from pathlib import Path

expected = tuple(map(int, Path(".python-version").read_text().strip().split(".")))
if sys.version_info[:2] != expected:
    sys.exit("Existing .venv uses a different Python; recreate it with the pinned version after review.")
'
uv pip sync --python .venv --require-hashes --only-binary :all: requirements.lock
uv pip check --python .venv
PYTHONPATH=src:freecad_addon uv run --no-project --offline --python .venv \
    python -B -m unittest discover -s tests -p 'test_*.py' -v
uvx --python "$python_version" --from 'ruff==0.17.8' ruff check src freecad_addon tests scripts
