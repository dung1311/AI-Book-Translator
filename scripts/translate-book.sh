#!/usr/bin/env bash
# Translate a PDF book end to end: extract -> translate -> render.
# Usage: scripts/translate-book.sh <book.pdf> <technical|literary> <output-dir>
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "usage: $0 <book.pdf> <technical|literary> <output-dir>" >&2
  exit 2
fi

pdf="$1"
genre="$2"
out="$3"

export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"

uv run abt-extract extract "$pdf" --out "$out"
uv run abt-translate "$out/source.ir.json" --genre "$genre" -o "$out"
uv run abt-render "$out/render.ir.json" --pdf "$pdf" -o "$out"
