# Run the checks CI runs

CI runs two jobs on every push, both in [.github/workflows/ci.yml](../.github/workflows/ci.yml). `checks` runs the Python side, from lint and the tests to the secret scan over the full history. `web` runs the page's lint, types, unit tests and build.

`bash scripts/ci_local.sh` runs every check CI runs and prints each check's own exit code, and its web checks need Node 22.13 or later. CI runs the web checks as a second job beside the others, and pins gitleaks 8.30.1, while the local run uses the gitleaks on your PATH. If Node can't run, set `CI_LOCAL_SKIP_WEB=1` and the web steps print `NOT RUN`. The test suite runs on Python 3.13, which uv reads from `.python-version`. Argparse help text differs on 3.12, and one docs check compares it.
