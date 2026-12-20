#!/bin/bash
# Run locally from a terminal. Never pass credentials as command-line arguments.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
unset PYTHONPATH PYTHONHOME
py=""
for command in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$command" >/dev/null && "$command" -c 'import sys; sys.exit(not (3,10)<=sys.version_info[:2]<(3,14))'; then
    py="$command"
    break
  fi
done
[[ -n "$py" ]] || { echo 'Use Python 3.10–3.13 (3.12 recommended)'; exit 1; }
(
  unset OPENAI_API_KEY ANTHROPIC_API_KEY
  "$py" -m venv raw/paired-v1/env
  if [[ "$(uname -s)" == Darwin ]]; then
    raw/paired-v1/env/bin/python -m pip install --disable-pip-version-check --only-binary=:all: -q 'truststore==0.10.4'
  fi
  raw/paired-v1/env/bin/python -m scripts.paired_vision
)
if [[ $# == 1 && ( "$1" == --live || "$1" == --resume-anthropic-401 ) ]]; then
  if [[ "$1" == --resume-anthropic-401 ]]; then
    # Ignore a stale exported value in this child shell only.
    unset ANTHROPIC_API_KEY
    raw/paired-v1/env/bin/python -m scripts.paired_vision --interactive --live --resume-anthropic-401
  else
    raw/paired-v1/env/bin/python -m scripts.paired_vision --interactive --live
  fi
  if [[ "$(uname -s)" == Darwin ]]; then
    open -R raw/paired-v1/comparison.json || true
  fi
fi
