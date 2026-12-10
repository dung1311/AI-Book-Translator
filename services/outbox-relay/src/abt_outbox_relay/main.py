"""Outbox relay: publishes unpublished outbox rows to Kafka in write order."""

import argparse
import json
import logging
import signal
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType
from typing import Any

from confluent_kafka import KafkaError, KafkaException, Message, Producer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from abt_library.errors import AppConfigError
from abt_library.settings import KafkaSettings, RelaySettings, load_app_settings
from abt_storage.db import make_engine, make_session_factory
from abt_storage.models import OutboxEvent

_EVENT_TYPE_HEADER = "event_type"
_EVENT_ID_HEADER = "event_id"
_CLIENT_SUFFIX = "outbox-relay"

_log = logging.getLogger(__name__)


class RelayError(Exception):
    """Raised when Kafka does not acknowledge every message of a batch."""


def producer_config(settings: KafkaSettings) -> dict[str, Any]:
    """Return the configuration of an idempotent producer that waits for all replicas.

    Args:
        settings: Kafka settings.

    Returns:
        librdkafka configuration.
    """
    return {
        "bootstrap.servers": settings.bootstrap_servers,
        "client.id": f"{settings.client_id}-{_CLIENT_SUFFIX}",
        "acks": "all",
        "enable.idempotence": True,
    }


class OutboxRelay:
    """Move outbox rows to Kafka and mark them published."""

    def __init__(
        self, sessions: sessionmaker[Session], producer: Producer, settings: RelaySettings
    ) -> None:
        """Create the relay.

        Args:
            sessions: Database session factory.
            producer: Kafka producer.
            settings: Relay settings.
        """
        self._sessions = sessions
        self._producer = producer
        self._settings = settings

    def publish_batch(self) -> int:
        """Publish the oldest unpublished rows and mark them in one transaction.

        Rows locked by another relay are skipped. When Kafka does not acknowledge every
        message, queued messages are purged and the transaction is rolled back, so the
        rows are sent again later.

        Returns:
            Number of rows published.

        Raises:
            RelayError: If a message was not acknowledged within the flush timeout.
        """
        with self._sessions.begin() as session:
            rows = session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None))
                .order_by(OutboxEvent.id)
                .limit(self._settings.batch_size)
                .with_for_update(skip_locked=True)
            ).all()
            if not rows:
                return 0
            errors: list[KafkaError] = []

            def delivered(error: KafkaError | None, _message: Message) -> None:
                if error is not None:
                    errors.append(error)

            for row in rows:
                self._producer.produce(
                    row.topic,
                    key=row.aggregate_id.encode(),
                    value=json.dumps(row.envelope).encode(),
                    headers=[
                        (_EVENT_TYPE_HEADER, row.event_type.encode()),
                        (_EVENT_ID_HEADER, row.event_id.encode()),
                    ],
                    on_delivery=delivered,
                )
            pending = self._producer.flush(self._settings.flush_timeout_s)
            if pending or errors:
                self._producer.purge()
                self._producer.flush(0)
                reason = errors[0].str() if errors else f"{pending} messages not acknowledged"
                raise RelayError(reason)
            stamp = datetime.now(UTC).replace(tzinfo=None)
            for row in rows:
                row.published_at = stamp
            return len(rows)

    def run(self, stop: threading.Event) -> None:
        """Publish batches until ``stop`` is set, waiting when idle or after failures."""
        while not stop.is_set():
            try:
                count = self.publish_batch()
            except (RelayError, KafkaException, SQLAlchemyError) as exc:
                _log.warning("Outbox batch not published, retrying: %s", exc)
                stop.wait(self._settings.retry_delay_s)
                continue
            if count:
                _log.info("Published %d outbox events", count)
            else:
                stop.wait(self._settings.poll_interval_s)


def main(argv: list[str] | None = None) -> int:
    """Run the outbox relay until SIGTERM or SIGINT.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Publish Postgres outbox rows to Kafka")
    parser.add_argument("--config", type=Path, default=None, help="app.yaml to use")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        settings = load_app_settings(args.config)
    except AppConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    engine = make_engine(settings.infrastructure.database_url)
    producer = Producer(producer_config(settings.kafka))
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    _log.info("Outbox relay started")
    try:
        OutboxRelay(make_session_factory(engine), producer, settings.kafka.relay).run(stop)
    finally:
        producer.flush(settings.kafka.relay.flush_timeout_s)
        engine.dispose()
    return 0
