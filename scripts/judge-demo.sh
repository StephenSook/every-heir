#!/usr/bin/env bash
# The keyless quick start: replay every family and check the shares against the court figures.
#
#   bash scripts/judge-demo.sh                  # what the README's quick start runs
#   bash scripts/judge-demo.sh --development    # any check-opinions option passes through
#
# With uv installed it runs `uv run --frozen everyheir check-opinions`. Without uv it makes a
# virtual environment in .venv-pip with python3 -m venv, installs relate-db from
# requirements.txt (exported from uv.lock, every wheel hash-checked) and this project, then
# runs the same command. Install messages go to stderr, so stdout is the check's output alone.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if command -v uv >/dev/null 2>&1; then
    exec uv run --frozen everyheir check-opinions "$@"
fi

python=${PYTHON:-python3}
if ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' >/dev/null 2>&1; then
    echo "judge-demo: needs uv, or Python 3.12 or later as $python" >&2
    exit 2
fi
if [[ ! -x .venv-pip/bin/python ]]; then
    "$python" -m venv .venv-pip >&2
fi
pip=(.venv-pip/bin/python -m pip install --quiet --disable-pip-version-check)
"${pip[@]}" --require-hashes -r requirements.txt >&2
"${pip[@]}" --no-deps -e . >&2
exec .venv-pip/bin/everyheir check-opinions "$@"
