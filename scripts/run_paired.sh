#!/bin/bash
# Run locally from a terminal. Never pass credentials as command-line arguments.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export DEEP_RAW=raw/paired-v1/pdf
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
  raw/paired-v1/env/bin/python -m pip install --disable-pip-version-check --only-binary=:all: -q 'pypdfium2==4.30.0' 'pillow==11.3.0' \
    'truststore==0.10.4; sys_platform == "darwin"'
  raw/paired-v1/env/bin/python -m scripts.paired_vision --fetch
)
if [[ "${1:-}" == --live && $# == 1 ]]; then
  raw/paired-v1/env/bin/python -m scripts.paired_vision --interactive --live
  if [[ "$(uname -s)" == Darwin ]]; then
    open -R raw/paired-v1/comparison.json || true
  fi
fi
