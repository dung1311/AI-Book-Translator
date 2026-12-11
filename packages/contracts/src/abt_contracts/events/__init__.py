"""Kafka event envelope, payload schemas and topic routing."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = 1
API_ORIGIN = "api"
DLQ_SUFFIX = ".dlq"


class EventType(StrEnum):
    """Names of the events, in the past tense."""

    DOCUMENT_UPLOADED = "DocumentUploaded"
    EXTRACTION_COMPLETED = "ExtractionCompleted"
    RENDER_COMPLETED = "RenderCompleted"
    JOB_COMPLETED = "JobCompleted"
    JOB_FAILED = "JobFailed"
    BATCH_TRANSLATED = "BatchTranslated"
    TRANSLATION_EDITED = "TranslationEdited"
    GLOSSARY_APPROVED = "GlossaryApproved"
    INFERENCE_COMPLETED = "InferenceCompleted"


class Topic(StrEnum):
    """Kafka topics carrying the events."""

    DOCUMENT = "book.document.events"
    TRANSLATION = "book.translation.events"
    USAGE = "inference.usage"


class _Payload(BaseModel):
    """Base of the event payloads: immutable, no unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class DocumentUploaded(_Payload):
    """A book was created from an uploaded PDF."""

    title: str
    author: str
    file_name: str
    page_count: int
    genre: str
    source_lang: str


class ExtractionCompleted(_Payload):
    """The source IR of a book was stored."""

    job_id: str
    extractor_version: str
    block_count: int


class RenderCompleted(_Payload):
    """The Vietnamese PDF of a book was rendered."""

    job_id: str
    render_id: str
    warning_count: int


class JobCompleted(_Payload):
    """A workflow run of a book finished successfully.

    Attributes:
        job_id: Job identifier.
        kind: Job kind.
        title: Book title.
        failed_blocks: Blocks of the book left untranslated; 0 in events written
            before the field existed.
    """

    job_id: str
    kind: str
    title: str
    failed_blocks: int = 0


class JobFailed(_Payload):
    """A workflow run of a book failed."""

    job_id: str
    kind: str
    title: str
    message: str


class BatchTranslated(_Payload):
    """One translation batch of a job finished."""

    job_id: str
    batch_index: int
    item_ids: list[str]
    failed_ids: list[str]


class TranslationEdited(_Payload):
    """The translation of a block changed after the first run."""

    block_id: str
    kind: str
    source_text: str
    previous_text: str | None
    text: str | None
    note: str


class GlossaryApproved(_Payload):
    """The user approved the translation notes of a book."""

    job_id: str
    term_count: int
    address_count: int


class InferenceCompleted(_Payload):
    """Model calls of one activity finished."""

    job_id: str
    book_id: str
    purpose: str
    profile: str
    model: str
    requests: int
    tokens_in: int
    tokens_out: int


PAYLOADS: dict[EventType, type[_Payload]] = {
    EventType.DOCUMENT_UPLOADED: DocumentUploaded,
    EventType.EXTRACTION_COMPLETED: ExtractionCompleted,
    EventType.RENDER_COMPLETED: RenderCompleted,
    EventType.JOB_COMPLETED: JobCompleted,
    EventType.JOB_FAILED: JobFailed,
    EventType.BATCH_TRANSLATED: BatchTranslated,
    EventType.TRANSLATION_EDITED: TranslationEdited,
    EventType.GLOSSARY_APPROVED: GlossaryApproved,
    EventType.INFERENCE_COMPLETED: InferenceCompleted,
}

TOPICS: dict[EventType, Topic] = {
    EventType.DOCUMENT_UPLOADED: Topic.DOCUMENT,
    EventType.EXTRACTION_COMPLETED: Topic.DOCUMENT,
    EventType.RENDER_COMPLETED: Topic.DOCUMENT,
    EventType.JOB_COMPLETED: Topic.DOCUMENT,
    EventType.JOB_FAILED: Topic.DOCUMENT,
    EventType.BATCH_TRANSLATED: Topic.TRANSLATION,
    EventType.TRANSLATION_EDITED: Topic.TRANSLATION,
    EventType.GLOSSARY_APPROVED: Topic.TRANSLATION,
    EventType.INFERENCE_COMPLETED: Topic.USAGE,
}

_EVENT_TYPES = {payload: event_type for event_type, payload in PAYLOADS.items()}


class Envelope(BaseModel):
    """Common wrapper of every event.

    Attributes:
        event_id: Unique event identifier, used for de-duplication.
        event_type: Event name.
        schema_version: Version of the payload schema.
        occurred_at: UTC time of the change.
        aggregate_id: Book identifier, also the Kafka message key; the job id for
            ``InferenceCompleted``.
        correlation_id: Workflow id or request origin, empty when unknown.
        payload: Event payload as JSON data.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: str
    event_type: EventType
    schema_version: int
    occurred_at: datetime
    aggregate_id: str
    correlation_id: str
    payload: dict[str, Any]

    @property
    def topic(self) -> Topic:
        """Return the topic of the event."""
        return TOPICS[self.event_type]

    def parsed(self) -> _Payload:
        """Return the payload validated against the schema of its event type.

        Raises:
            pydantic.ValidationError: If the payload does not match the schema.
        """
        return PAYLOADS[self.event_type].model_validate(self.payload)


def make_event(payload: _Payload, aggregate_id: str, correlation_id: str = "") -> Envelope:
    """Wrap a payload in a new envelope.

    Args:
        payload: Event payload; its class selects the event type.
        aggregate_id: Book identifier, or job identifier for usage events.
        correlation_id: Workflow id or request origin.

    Returns:
        Envelope with a new random event id and the current UTC time.
    """
    return Envelope(
        event_id=str(uuid.uuid4()),
        event_type=_EVENT_TYPES[type(payload)],
        schema_version=SCHEMA_VERSION,
        occurred_at=datetime.now(UTC),
        aggregate_id=aggregate_id,
        correlation_id=correlation_id,
        payload=payload.model_dump(mode="json"),
    )


def json_schemas() -> dict[str, dict[str, Any]]:
    """Return the JSON Schema of the envelope and of every payload, by name."""
    schemas = {"Envelope": Envelope.model_json_schema()}
    schemas.update(
        {event_type.value: model.model_json_schema() for event_type, model in PAYLOADS.items()}
    )
    return schemas
