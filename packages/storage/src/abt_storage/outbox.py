"""Transactional outbox writes."""

from collections.abc import Iterable
from datetime import UTC, datetime

from opentelemetry import propagate
from sqlalchemy.orm import Session

from abt_contracts.events import Envelope
from abt_storage.models import OutboxEvent


def add_events(session: Session, events: Iterable[Envelope]) -> None:
    """Add events to the outbox in the caller's transaction.

    Args:
        session: Session of the transaction that writes the described change.
        events: Events to publish after the transaction commits.
    """
    stamp = datetime.now(UTC).replace(tzinfo=None)
    trace_context: dict[str, str] = {}
    propagate.inject(trace_context)
    for event in events:
        session.add(
            OutboxEvent(
                event_id=event.event_id,
                topic=event.topic,
                event_type=event.event_type,
                aggregate_id=event.aggregate_id,
                envelope=event.model_dump(mode="json"),
                created_at=stamp,
                published_at=None,
                trace_context=trace_context,
            )
        )
