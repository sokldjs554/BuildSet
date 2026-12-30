#!/bin/bash
# Reproducible, offline-after-download CPU inference on Linux x86_64.
set -euo pipefail
dst=${1:?set the model directory}
mkdir -p "$dst/runner"
cd "$dst"
fetch() {
  local file=$1 url=$2 sha=$3
  if [[ ! -f $file ]] || ! echo "$sha  $file" | sha256sum -c --status; then
    curl --retry 3 -fsSL "$url" -o "$file.part"
    echo "$sha  $file.part" | sha256sum -c -
    mv "$file.part" "$file"
  fi
}
fetch q.gguf "https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/50968a4468ef4233ed78cd7c3de230dd1d61a56b/Qwen3-0.6B-Q4_K_M.gguf" ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a
fetch llama.tgz "https://github.com/ggml-org/llama.cpp/releases/download/b7400/llama-b7400-bin-ubuntu-x64.tar.gz" 1d9db19b6002dd1a86c71730f147b98e7810ab4ecfe874a6ada408dcf6e88801
tar -xzf llama.tgz --strip-components=1 -C runner
