"""Consumer runtime: at-least-once handling with de-duplication, retries and a DLQ."""

import logging
import threading
import time
from datetime import UTC, datetime
from typing import Protocol

from confluent_kafka import Consumer, KafkaError, KafkaException, Message, Producer
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.events import DLQ_SUFFIX, Envelope
from abt_library.settings import ConsumerSettings
from abt_storage.models import ProcessedEvent

_REASON_HEADER = "dlq_reason"
_CONSUMER_HEADER = "dlq_consumer"
_ATTEMPTS_HEADER = "dlq_attempts"
_MAX_REASON_CHARS = 1000

_log = logging.getLogger(__name__)


class PermanentError(Exception):
    """Raised by a handler for an event that can never be handled; it goes to the DLQ."""


class Handler(Protocol):
    """Event handler of one consumer group."""

    name: str
    topics: list[str]

    def handle(self, session: Session, event: Envelope) -> None:
        """Apply an event inside the transaction that records it as processed.

        Raises:
            PermanentError: If the event can never be handled.
        """
        ...


def utc_now() -> datetime:
    """Return the current UTC time without time zone information."""
    return datetime.now(UTC).replace(tzinfo=None)


class ConsumerRunner:
    """Poll a consumer group, handle each message once and commit its offset."""

    def __init__(
        self,
        handler: Handler,
        sessions: sessionmaker[Session],
        consumer: Consumer,
        producer: Producer,
        settings: ConsumerSettings,
    ) -> None:
        """Create the runner.

        Args:
            handler: Event handler.
            sessions: Database session factory.
            consumer: Kafka consumer of the handler's group, offsets committed manually.
            producer: Kafka producer of DLQ messages.
            settings: Consumer settings.
        """
        self._handler = handler
        self._sessions = sessions
        self._consumer = consumer
        self._producer = producer
        self._settings = settings

    def _apply(self, event: Envelope) -> None:
        """Handle an event unless the group already processed it, in one transaction."""
        with self._sessions.begin() as session:
            recorded = session.execute(
                insert(ProcessedEvent)
                .values(
                    consumer=self._handler.name, event_id=event.event_id, processed_at=utc_now()
                )
                .on_conflict_do_nothing()
                .returning(ProcessedEvent.event_id)
            ).first()
            if recorded is None:
                return
            self._handler.handle(session, event)

    def process(self, message: Message) -> None:
        """Handle one message, retrying failures and sending it to the DLQ at the end.

        Raises:
            KafkaException: If the DLQ message is not acknowledged.
        """
        try:
            event = Envelope.model_validate_json(message.value() or b"")
        except ValidationError as exc:
            self._dead_letter(message, f"Invalid envelope: {exc}", 1)
            return
        attempts = self._settings.max_attempts
        for attempt in range(1, attempts + 1):
            try:
                self._apply(event)
                return
            except PermanentError as exc:
                self._dead_letter(message, str(exc), attempt)
                return
            except Exception as exc:
                if attempt == attempts:
                    self._dead_letter(message, f"{type(exc).__name__}: {exc}", attempt)
                    return
                delay = self._settings.retry_backoff_s * 2 ** (attempt - 1)
                _log.warning(
                    "%s failed on %s (attempt %d/%d), retrying in %.1fs: %s",
                    self._handler.name,
                    event.event_id,
                    attempt,
                    attempts,
                    delay,
                    exc,
                )
                time.sleep(delay)

    def _dead_letter(self, message: Message, reason: str, attempts: int) -> None:
        """Copy a message to the DLQ of its topic with the failure reason.

        Raises:
            KafkaException: If the DLQ message is not acknowledged.
        """
        topic = f"{message.topic()}{DLQ_SUFFIX}"
        errors: list[KafkaError] = []

        def delivered(error: KafkaError | None, _message: Message) -> None:
            if error is not None:
                errors.append(error)

        original = message.headers() or []
        headers: list[tuple[str, str | bytes | None]] = list(
            original.items() if isinstance(original, dict) else original
        )
        headers += [
            (_REASON_HEADER, reason[:_MAX_REASON_CHARS].encode()),
            (_CONSUMER_HEADER, self._handler.name.encode()),
            (_ATTEMPTS_HEADER, str(attempts).encode()),
        ]
        self._producer.produce(
            topic,
            key=message.key(),
            value=message.value(),
            headers=headers,
            on_delivery=delivered,
        )
        self._producer.flush()
        if errors:
            raise KafkaException(errors[0])
        _log.error("%s sent a message to %s: %s", self._handler.name, topic, reason)

    def run(self, stop: threading.Event) -> None:
        """Consume until ``stop`` is set, committing each offset after its message."""
        self._consumer.subscribe(self._handler.topics)
        try:
            while not stop.is_set():
                message = self._consumer.poll(self._settings.poll_timeout_s)
                if message is None:
                    continue
                error = message.error()
                if error is not None:
                    _log.warning("%s poll error: %s", self._handler.name, error)
                    continue
                self.process(message)
                self._consumer.commit(message=message, asynchronous=False)
        finally:
            self._consumer.close()
