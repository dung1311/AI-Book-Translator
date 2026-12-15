#!/usr/bin/env bash
# Regenerate the extraction fixtures (tests/fixtures/pdfs and ground_truth) inside the
# running api container, which has WeasyPrint and its fonts.
# Usage: scripts/generate-fixtures.sh [fixture name ...]
set -euo pipefail

cd "$(dirname "$0")/.."
work=/tmp/abt-fixtures
docker compose exec -T -u root api rm -rf "$work"
docker compose cp tests/fixtures "api:$work" >/dev/null 2>&1
docker compose exec -T -u root api chown -R "$(docker compose exec -T api id -u)" "$work"
docker compose exec -T api python "$work/generate.py" "$@"
docker compose cp "api:$work/pdfs/." tests/fixtures/pdfs >/dev/null 2>&1
docker compose cp "api:$work/ground_truth/." tests/fixtures/ground_truth >/dev/null 2>&1
docker compose exec -T -u root api rm -rf "$work"
