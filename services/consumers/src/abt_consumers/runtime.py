"""Consumer runtime: at-least-once handling with de-duplication, retries and a DLQ."""

import logging
import threading
import time
from datetime import UTC, datetime
from typing import Protocol

from confluent_kafka import Consumer, KafkaError, KafkaException, Message, Producer
from opentelemetry import metrics, propagate, trace
from opentelemetry.trace import SpanKind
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
_tracer = trace.get_tracer("abt.consumers")
_meter = metrics.get_meter("abt.consumers")
_MESSAGES = _meter.create_counter(
    "abt.consumer.messages", unit="{message}", description="Consumed messages by outcome"
)
_DURATION = _meter.create_histogram(
    "abt.consumer.duration", unit="s", description="Time to handle one message"
)
_HANDLED = "handled"
_DUPLICATE = "duplicate"
_RETRIED = "retried"
_DEAD_LETTERED = "dead_lettered"


def _text_headers(message: Message) -> dict[str, str]:
    """Return the message headers decoded as UTF-8 text."""
    headers = message.headers() or []
    pairs = headers.items() if isinstance(headers, dict) else headers
    return {
        name: value.decode(errors="replace") if isinstance(value, bytes) else (value or "")
        for name, value in pairs
    }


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

    def _apply(self, event: Envelope) -> bool:
        """Handle an event unless the group already processed it, in one transaction.

        Returns:
            Whether the event was handled; ``False`` for a duplicate.
        """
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
                return False
            self._handler.handle(session, event)
            return True

    def process(self, message: Message) -> None:
        """Handle one message, retrying failures and sending it to the DLQ at the end.

        Raises:
            KafkaException: If the DLQ message is not acknowledged.
        """
        started = time.monotonic()
        parent = propagate.extract(_text_headers(message))
        with _tracer.start_as_current_span(
            f"process {message.topic()}",
            context=parent,
            kind=SpanKind.CONSUMER,
            attributes={
                "messaging.system": "kafka",
                "messaging.destination.name": message.topic() or "",
                "messaging.consumer.group.name": self._handler.name,
            },
        ) as span:
            outcome = self._process(message)
            span.set_attribute("abt.outcome", outcome)
        attributes = {"consumer": self._handler.name, "outcome": outcome}
        _MESSAGES.add(1, attributes)
        _DURATION.record(time.monotonic() - started, attributes)

    def _process(self, message: Message) -> str:
        """Handle one message with retries; return its outcome.

        Raises:
            KafkaException: If the DLQ message is not acknowledged.
        """
        try:
            event = Envelope.model_validate_json(message.value() or b"")
        except ValidationError as exc:
            self._dead_letter(message, f"Invalid envelope: {exc}", 1)
            return _DEAD_LETTERED
        attempts = self._settings.max_attempts
        for attempt in range(1, attempts + 1):
            try:
                return _HANDLED if self._apply(event) else _DUPLICATE
            except PermanentError as exc:
                self._dead_letter(message, str(exc), attempt)
                return _DEAD_LETTERED
            except Exception as exc:
                if attempt == attempts:
                    self._dead_letter(message, f"{type(exc).__name__}: {exc}", attempt)
                    return _DEAD_LETTERED
                _MESSAGES.add(1, {"consumer": self._handler.name, "outcome": _RETRIED})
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
        return _DEAD_LETTERED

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
