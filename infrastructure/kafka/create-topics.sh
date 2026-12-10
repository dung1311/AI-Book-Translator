#!/bin/bash
# Creates the event topics and their dead letter topics when they do not exist.
set -euo pipefail

DAY_MS=86400000

create() {
  local topic=$1 partitions=$2 retention_days=$3
  /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$BOOTSTRAP" --create --if-not-exists \
    --topic "$topic" --partitions "$partitions" --replication-factor 3 \
    --config min.insync.replicas=2 --config retention.ms=$((retention_days * DAY_MS))
}

create book.document.events 3 30
create book.translation.events 3 30
create inference.usage 6 90
create book.document.events.dlq 1 30
create book.translation.events.dlq 1 30
create inference.usage.dlq 1 30

/opt/kafka/bin/kafka-topics.sh --bootstrap-server "$BOOTSTRAP" --list
