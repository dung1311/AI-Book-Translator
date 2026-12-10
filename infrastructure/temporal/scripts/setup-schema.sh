#!/bin/sh
# Applies every schema version to the Temporal databases created by the Postgres init script.
set -eu
: "${POSTGRES_SEEDS:?}" "${POSTGRES_USER:?}" "${SQL_PASSWORD:?}"
PORT="${DB_PORT:-5432}"
SCHEMA_DIR=/etc/temporal/schema/postgresql/v12
until nc -z "$POSTGRES_SEEDS" "$PORT"; do sleep 1; done
for pair in "temporal:temporal" "temporal_visibility:visibility"; do
  db="${pair%%:*}"
  dir="${pair#*:}"
  tool="temporal-sql-tool --plugin postgres12 --ep $POSTGRES_SEEDS -u $POSTGRES_USER -p $PORT --db $db"
  $tool setup-schema -v 0.0
  $tool update-schema -d "$SCHEMA_DIR/$dir/versioned"
done
echo "Temporal schema ready"
