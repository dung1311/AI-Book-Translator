"""Event handlers of the consumer groups."""

import json
import logging

import httpx
import redis
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from abt_consumers.runtime import PermanentError, utc_now
from abt_contracts.events import (
    Envelope,
    InferenceCompleted,
    JobCompleted,
    JobFailed,
    Topic,
    TranslationEdited,
)
from abt_library.settings import MemorySettings, ModelPrice, NotifierSettings
from abt_storage.models import EMBEDDING_DIMENSIONS, AuditEntry, Book, MemoryEntry, UsageDaily
from abt_translation.prompts import plain_text

_TOKENS_PER_PRICE_UNIT = 1_000_000
_MANUAL_EDIT = "manual"
_NOTIFIED_JOB_KINDS = frozenset({"book"})
_DONE_LEVEL = "success"
_FAILED_LEVEL = "error"
_MAX_MESSAGE_CHARS = 300

_log = logging.getLogger(__name__)


class AuditLog:
    """Store every event as an immutable audit entry."""

    name = "audit-log"
    topics: list[str] = [topic.value for topic in Topic]  # noqa: RUF012

    def handle(self, session: Session, event: Envelope) -> None:
        """Insert the audit entry of an event."""
        session.execute(
            insert(AuditEntry)
            .values(
                event_id=event.event_id,
                event_type=event.event_type,
                aggregate_id=event.aggregate_id,
                correlation_id=event.correlation_id,
                occurred_at=event.occurred_at.replace(tzinfo=None),
                payload=event.payload,
                recorded_at=utc_now(),
            )
            .on_conflict_do_nothing(index_elements=[AuditEntry.event_id])
        )


class CostMeter:
    """Sum model usage and estimated cost per day, profile and model."""

    name = "cost-meter"
    topics: list[str] = [Topic.USAGE.value]  # noqa: RUF012

    def __init__(self, prices: dict[str, ModelPrice]) -> None:
        """Create the meter.

        Args:
            prices: Model prices by model identifier.
        """
        self._prices = prices

    def handle(self, session: Session, event: Envelope) -> None:
        """Add the usage of an ``InferenceCompleted`` event to its day."""
        usage = event.parsed()
        if not isinstance(usage, InferenceCompleted):
            return
        price = self._prices.get(usage.model)
        cost = (
            (usage.tokens_in * price.input + usage.tokens_out * price.output)
            / _TOKENS_PER_PRICE_UNIT
            if price
            else 0.0
        )
        statement = insert(UsageDaily).values(
            day=event.occurred_at.date(),
            profile=usage.profile,
            model=usage.model,
            requests=usage.requests,
            tokens_in=usage.tokens_in,
            tokens_out=usage.tokens_out,
            cost_usd=cost,
        )
        session.execute(
            statement.on_conflict_do_update(
                index_elements=[UsageDaily.day, UsageDaily.profile, UsageDaily.model],
                set_={
                    "requests": UsageDaily.requests + statement.excluded.requests,
                    "tokens_in": UsageDaily.tokens_in + statement.excluded.tokens_in,
                    "tokens_out": UsageDaily.tokens_out + statement.excluded.tokens_out,
                    "cost_usd": UsageDaily.cost_usd + statement.excluded.cost_usd,
                },
            )
        )


class MemoryIndexer:
    """Embed manually edited translations into the translation memory."""

    name = "tm-indexer"
    topics: list[str] = [Topic.TRANSLATION.value]  # noqa: RUF012

    def __init__(self, settings: MemorySettings, client: httpx.Client) -> None:
        """Create the indexer.

        Args:
            settings: Translation memory settings.
            client: HTTP client of the embeddings API.
        """
        self._settings = settings
        self._client = client

    def _embed(self, text: str) -> list[float]:
        """Return the embedding of a text.

        Raises:
            httpx.HTTPError: If the request fails.
            PermanentError: If the vector does not have the stored dimensions.
        """
        response = self._client.post(
            f"{self._settings.embedding_url.rstrip('/')}/embeddings",
            json={"model": self._settings.model, "input": [text]},
            timeout=self._settings.timeout_s,
        )
        response.raise_for_status()
        vector = response.json()["data"][0]["embedding"]
        if len(vector) != EMBEDDING_DIMENSIONS:
            raise PermanentError(
                f"Embedding has {len(vector)} dimensions, expected {EMBEDDING_DIMENSIONS}"
            )
        return [float(value) for value in vector]

    def handle(self, session: Session, event: Envelope) -> None:
        """Upsert the memory entry of a manual ``TranslationEdited`` event."""
        edit = event.parsed()
        if not isinstance(edit, TranslationEdited) or edit.kind != _MANUAL_EDIT or not edit.text:
            return
        if session.get(Book, event.aggregate_id) is None:
            return
        source = plain_text(edit.source_text).strip()
        if not source:
            return
        embedding = self._embed(source[: self._settings.max_chars])
        statement = insert(MemoryEntry).values(
            book_id=event.aggregate_id,
            block_id=edit.block_id,
            source_text=edit.source_text,
            target_text=edit.text,
            embedding=embedding,
            model=self._settings.model,
            updated_at=utc_now(),
        )
        session.execute(
            statement.on_conflict_do_update(
                index_elements=[MemoryEntry.book_id, MemoryEntry.block_id],
                set_={
                    "source_text": statement.excluded.source_text,
                    "target_text": statement.excluded.target_text,
                    "embedding": statement.excluded.embedding,
                    "model": statement.excluded.model,
                    "updated_at": statement.excluded.updated_at,
                },
            )
        )


class Notifier:
    """Announce finished and failed book jobs to the web UI and an optional webhook."""

    name = "notifier"
    topics: list[str] = [Topic.DOCUMENT.value]  # noqa: RUF012

    def __init__(self, settings: NotifierSettings, client: redis.Redis, http: httpx.Client) -> None:
        """Create the notifier.

        Args:
            settings: Notifier settings.
            client: Redis client.
            http: HTTP client of the webhook.
        """
        self._settings = settings
        self._redis = client
        self._http = http

    def handle(self, session: Session, event: Envelope) -> None:
        """Send the notification of a ``JobCompleted`` or ``JobFailed`` book event."""
        del session
        job = event.parsed()
        if not isinstance(job, JobCompleted | JobFailed) or job.kind not in _NOTIFIED_JOB_KINDS:
            return
        if isinstance(job, JobCompleted):
            level, text = _DONE_LEVEL, f"Đã dịch xong “{job.title}”"
        else:
            level = _FAILED_LEVEL
            text = f"Dịch “{job.title}” bị lỗi: {job.message[:_MAX_MESSAGE_CHARS]}"
        notice = {
            "event_id": event.event_id,
            "book_id": event.aggregate_id,
            "level": level,
            "text": text,
            "occurred_at": event.occurred_at.isoformat(),
        }
        self._redis.xadd(
            self._settings.stream,
            {"notice": json.dumps(notice, ensure_ascii=False)},
            maxlen=self._settings.max_len,
            approximate=True,
        )
        if self._settings.webhook_url:
            response = self._http.post(
                self._settings.webhook_url, json=notice, timeout=self._settings.timeout_s
            )
            response.raise_for_status()
