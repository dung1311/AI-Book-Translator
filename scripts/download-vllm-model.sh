#!/usr/bin/env bash
# Downloads the vLLM translation model (VLLM_MODEL at VLLM_MODEL_REVISION from .env,
# or the defaults below) into the Hugging Face cache at models/huggingface.
set -euo pipefail

model="${VLLM_MODEL:-cyankiwi/Qwen3.5-9B-AWQ-4bit}"
revision="${VLLM_MODEL_REVISION:-e4d2d39cede8c5d1716d824cd843e2889c648083}"
dest="${1:-models/huggingface}"
mkdir -p "$dest/hub"

uvx --from "huggingface_hub[cli]" hf download "$model" --revision "$revision" --cache-dir "$dest/hub"
