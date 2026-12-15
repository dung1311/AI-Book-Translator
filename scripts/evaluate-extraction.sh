#!/usr/bin/env bash
# Extract the fixture PDFs inside the running worker-cpu container, score them against
# tests/fixtures/ground_truth and write the IR files and reports to an output directory.
# The table model is reached at the container's ABT_OLLAMA_URL.
# Usage: scripts/evaluate-extraction.sh <output-dir> [fixture name ...]
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "usage: $0 <output-dir> [fixture name ...]" >&2
  exit 2
fi

cd "$(dirname "$0")/.."
out="$1"
shift
work=/tmp/abt-evaluation
docker compose exec -T -u root worker-cpu rm -rf "$work"
docker compose cp tests/fixtures "worker-cpu:$work" >/dev/null 2>&1
docker compose exec -T -u root worker-cpu python -c "
import os, yaml
from importlib.resources import files
config = yaml.safe_load((files('abt_extraction') / 'config' / 'inspection.yaml').read_text())
config['table']['vlm']['base_url'] = os.environ['ABT_OLLAMA_URL']
open('$work/inspection.yaml', 'w').write(yaml.safe_dump(config, allow_unicode=True))
"
docker compose exec -T -u root worker-cpu python -m abt_extraction.cli evaluate "$work" \
  --out "$work/out" --config "$work/inspection.yaml" --only "$@" 2>&1 | grep -v "Loading weights"
mkdir -p "$out"
docker compose cp "worker-cpu:$work/out/." "$out" >/dev/null 2>&1
docker compose exec -T -u root worker-cpu rm -rf "$work"
cat "$out/report.md"
