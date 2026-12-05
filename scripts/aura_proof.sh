#!/usr/bin/env bash
# Push the court store's data to a Neo4j or Aura instance, pull it back, and check the answers.
#
#     bash scripts/aura_proof.sh CREDS_FILE
#
# CREDS_FILE is the env file Aura gives you to download. Everything the script prints or logs
# hides the password and the instance host. The steps are in scripts/aura_proof.py.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
status=0
python3 -I "$here/aura_proof.py" "$@" || status=$?
case "$status" in
    0) exit 0 ;;  # the pulled data and its answers match the committed store
    1) exit 1 ;;  # a relate step failed, or the data or answers differ
    *) exit 2 ;;  # a missing file, no NEO4J_URI, no relate CLI, or bad arguments
esac
