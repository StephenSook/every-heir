#!/usr/bin/env bash
# The keyless quick start: replay every family and check the shares against the court figures.
#
#   bash scripts/judge-demo.sh                  # what the README's quick start runs
#   bash scripts/judge-demo.sh --development    # any check-opinions option passes through
#
# With uv installed it runs `uv run --frozen everyheir check-opinions`. Without uv it makes a
# virtual environment in .venv-pip with python3 -m venv, installs relate-db from
# requirements.txt (exported from uv.lock, every wheel hash-checked) and this project, then
# runs the same command. Install messages go to stderr. The last lines show the check summary
# followed by J. C. Reed's read-only holdings row or a hint to install the relate CLI.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if command -v uv >/dev/null 2>&1; then
    uv run --frozen everyheir check-opinions "$@"
else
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
    .venv-pip/bin/everyheir check-opinions "$@"
fi

if command -v relate >/dev/null 2>&1; then
    printf '\n%s\n' "J. C. Reed's row from the relate CLI, read-only on data/every-heir.rl:"
    DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)" | grep -F '"owner":"jc-reed"'
else
    printf '\n%s\n' "relate CLI is not on PATH. Run bash scripts/install-relate.sh (see README section 'Install the relate CLI')."
fi
