#!/usr/bin/env bash
# Push the court store's data to a Neo4j or Aura instance, pull it back, and check the answers.
#
#     bash scripts/aura_proof.sh CREDS_FILE
#
# CREDS_FILE is the env file Aura gives you to download. Everything the script prints or logs
# hides the password and the instance host. The steps are in scripts/aura_proof.py.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -I "$here/aura_proof.py" "$@"
