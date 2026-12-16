#!/usr/bin/env bash
# Build the images and start the whole stack with the chosen local translation runtime.
# Usage: scripts/up.sh <ollama|vllm>
# Containers of the other runtime are removed, so switching frees the GPU.
set -euo pipefail

if [[ $# -ne 1 || ( "$1" != "ollama" && "$1" != "vllm" ) ]]; then
  echo "usage: $0 <ollama|vllm>" >&2
  exit 2
fi
runtime="$1"
cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
  echo "missing .env: copy .env.example to .env and replace every change-me value" >&2
  exit 1
fi
if [[ "$runtime" == "vllm" && ! -d models/huggingface/hub ]]; then
  echo "missing vLLM model: run scripts/download-vllm-model.sh first" >&2
  exit 1
fi

compose=(docker compose -f docker-compose.yml -f "compose.$runtime.yml")
"${compose[@]}" build api
"${compose[@]}" up -d --remove-orphans
echo "Started with local runtime $runtime: http://127.0.0.1:8765"
