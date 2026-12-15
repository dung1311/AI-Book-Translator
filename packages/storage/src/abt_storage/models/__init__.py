"""SQLAlchemy ORM models of the application database."""

from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIMENSIONS = 1024


class Base(DeclarativeBase):
    """Declarative base of all ORM models."""

    type_annotation_map = {dict[str, Any]: JSONB, list[Any]: JSONB}  # noqa: RUF012


class Book(Base):
    """A PDF book and the summary of its current job.

    Attributes:
        id: Hex identifier, also the object key prefix of the book's files.
        title: Display title.
        author: Display author, empty when unknown.
        file_name: Original PDF file name.
        size_bytes: PDF size in bytes.
        source_sha256: SHA-256 of the PDF.
        page_count: Number of PDF pages.
        has_text_layer: Whether the PDF has extractable text.
        genre: Genre value of ``abt_contracts.ir.translation.Genre``.
        source_lang: Source language name used in prompts.
        profile: Model profile key of the app settings.
        model: Model identifier used for translation.
        status: Job status value of ``abt_orchestration.JobStatus``.
        step: Pipeline step value of ``abt_orchestration.JobStep``, or ``None``.
        progress_done: Finished units of the current step.
        progress_total: Total units of the current step, 0 when unknown.
        step_started_at: Start time of the current step.
        message: Last error or status message, empty when none.
        translated_count: Translated blocks of the current render IR.
        failed_count: Failed blocks of the current render IR.
        review_count: Blocks flagged for review in the current render IR.
        source_ir_key: Object key of the source IR, ``None`` before extraction.
        extractor_version: Version of the extractor that wrote the source IR.
        render_ir_key: Object key of the current render IR snapshot.
        render_id: Current render, ``None`` before the first render.
        workflow_id: Temporal workflow id of the current or last book job.
        web_research: Whether preparation searches the web for facts about the book.
        review_glossary: Whether the pipeline waits for the user after preparation.
        prepared_at: End time of the last preparation, ``None`` before it.
        created_at: Creation time.
        updated_at: Last change time.
    """

    __tablename__ = "books"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    source_sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer)
    has_text_layer: Mapped[bool]
    genre: Mapped[str] = mapped_column(String(32))
    source_lang: Mapped[str] = mapped_column(String(64))
    profile: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32))
    step: Mapped[str | None] = mapped_column(String(32))
    progress_done: Mapped[int] = mapped_column(Integer)
    progress_total: Mapped[int] = mapped_column(Integer)
    step_started_at: Mapped[datetime | None]
    message: Mapped[str] = mapped_column(Text)
    translated_count: Mapped[int] = mapped_column(Integer)
    failed_count: Mapped[int] = mapped_column(Integer)
    review_count: Mapped[int] = mapped_column(Integer)
    source_ir_key: Mapped[str | None] = mapped_column(Text)
    extractor_version: Mapped[str | None] = mapped_column(Text)
    render_ir_key: Mapped[str | None] = mapped_column(Text)
    render_id: Mapped[str | None] = mapped_column(String(32))
    workflow_id: Mapped[str | None] = mapped_column(Text)
    web_research: Mapped[bool]
    review_glossary: Mapped[bool]
    prepared_at: Mapped[datetime | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class Job(Base):
    """One workflow run for a book.

    Attributes:
        id: Hex identifier.
        book_id: Owning book.
        kind: Job kind value of ``abt_orchestration.JobKind``.
        workflow_id: Temporal workflow id.
        status: Final or current status value of ``abt_orchestration.JobStatus``.
        config: Job parameters without secrets, such as the profile and block ids.
        requests: Model requests sent.
        tokens_in: Prompt tokens used.
        tokens_out: Completion tokens used.
        created_at: Start time.
        finished_at: End time, ``None`` while running.
    """

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    workflow_id: Mapped[str] = mapped_column(Text, unique=True)
    status: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict[str, Any]]
    requests: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int] = mapped_column(BigInteger)
    tokens_out: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]


class Translation(Base):
    """Validated translation of one item, shared by every book.

    Attributes:
        cache_key: SHA-256 of the item text and everything sent with it.
        text: Translation with the source placeholders.
        model: Model identifier.
        prompt_version: Prompt version label.
        created_at: Creation time.
    """

    __tablename__ = "translations"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class BatchFailure(Base):
    """Item that could not be translated in a job.

    Attributes:
        job_id: Owning job.
        item_id: Item identifier (block id or table cell id).
        error: Last validation error.
    """

    __tablename__ = "batch_failures"

    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    error: Mapped[str] = mapped_column(Text)


class BlockRevision(Base):
    """One change of a block translation, never updated.

    Attributes:
        id: Autoincrement identifier.
        book_id: Owning book.
        block_id: Block identifier in the render IR.
        kind: ``manual`` for user edits, ``retranslate`` for model translations made
            after the first run.
        previous_text: Translation before the change, or ``None`` when there was none.
        text: Translation after the change, or ``None`` when the model failed.
        note: Description of the change, such as the glossary term that caused it.
        created_at: Change time.
    """

    __tablename__ = "block_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    block_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    previous_text: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class RevisionProposal(Base):
    """A model translation of a block waiting for the user to accept or reject it.

    Attributes:
        id: Autoincrement identifier.
        book_id: Owning book.
        block_id: Block identifier in the render IR.
        previous_text: Translation of the block when the proposal was made.
        translation: Proposed ``BlockTranslation`` as JSON.
        note: Description of the change, such as the glossary term that caused it.
        created_at: Proposal time.
    """

    __tablename__ = "revision_proposals"
    __table_args__ = (UniqueConstraint("book_id", "block_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    block_id: Mapped[str] = mapped_column(String(64))
    previous_text: Mapped[str | None] = mapped_column(Text)
    translation: Mapped[dict[str, Any]] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class GlossaryTerm(Base):
    """Required translation of a term in one book.

    Attributes:
        id: Autoincrement identifier.
        book_id: Owning book.
        source: Term in the source language.
        target: Required translation.
        kind: Term kind: ``person``, ``place``, ``organization`` or ``term``.
        origin: ``manual`` for terms entered by the user, ``auto`` for generated ones.
        created_at: Creation time.
        updated_at: Last change time.
    """

    __tablename__ = "glossary_terms"
    __table_args__ = (UniqueConstraint("book_id", "source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(Text)
    target: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))
    origin: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class BookProfile(Base):
    """Preparation results of a book: summary, characters and style guide.

    Attributes:
        book_id: Owning book.
        summary: Short summary of the book in the target language.
        style: Style guide of the translation.
        characters: Characters as ``{"name", "gender", "role"}`` objects.
        sources: Web pages used, as ``{"title", "url"}`` objects.
        research_message: Outcome of the web research, empty when not run.
        updated_at: Last change time.
    """

    __tablename__ = "book_profiles"

    book_id: Mapped[str] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    summary: Mapped[str] = mapped_column(Text)
    style: Mapped[str] = mapped_column(Text)
    characters: Mapped[list[Any]]
    sources: Mapped[list[Any]]
    research_message: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime]


class AddressTerm(Base):
    """How one character refers to themself and to another in a book.

    Attributes:
        id: Autoincrement identifier.
        book_id: Owning book.
        speaker: Speaking character.
        listener: Character spoken to.
        self_term: Word the speaker uses for themself.
        other_term: Word the speaker uses for the listener.
        from_chapter: First chapter the entry applies to; 0 for the whole book.
        origin: ``manual`` or ``auto``.
        created_at: Creation time.
        updated_at: Last change time.
    """

    __tablename__ = "address_terms"
    __table_args__ = (
        UniqueConstraint(
            "book_id",
            "speaker",
            "listener",
            "from_chapter",
            name="address_terms_book_id_speaker_listener_from_chapter_key",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    speaker: Mapped[str] = mapped_column(Text)
    listener: Mapped[str] = mapped_column(Text)
    self_term: Mapped[str] = mapped_column(Text)
    other_term: Mapped[str] = mapped_column(Text)
    from_chapter: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    origin: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class BookBrief(Base):
    """Web research result cached by book identity.

    Attributes:
        identity: SHA-256 of the normalized title and author.
        summary: Summary written from the web pages.
        characters: Characters as ``{"name", "gender", "role"}`` objects.
        sources: Web pages used, as ``{"title", "url"}`` objects.
        created_at: Creation time.
    """

    __tablename__ = "book_briefs"

    identity: Mapped[str] = mapped_column(String(64), primary_key=True)
    summary: Mapped[str] = mapped_column(Text)
    characters: Mapped[list[Any]]
    sources: Mapped[list[Any]]
    created_at: Mapped[datetime]


class Render(Base):
    """One rendering of a book's translation.

    Attributes:
        id: Hex identifier, also part of the output object keys.
        book_id: Owning book.
        options: Layout options used.
        render_ir_key: Render IR snapshot that was rendered.
        qa_report: Quality report, ``None`` while rendering.
        created_at: Start time.
    """

    __tablename__ = "renders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    options: Mapped[dict[str, Any]]
    render_ir_key: Mapped[str] = mapped_column(Text)
    qa_report: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime]


class Setting(Base):
    """Application setting stored as JSON.

    Attributes:
        key: Setting name.
        value: JSON value.
    """

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]]


class OutboxEvent(Base):
    """Event written with the change it describes, published to Kafka by the relay.

    Attributes:
        id: Autoincrement identifier, the publish order.
        event_id: Envelope event id.
        topic: Kafka topic.
        event_type: Event name.
        aggregate_id: Kafka message key.
        envelope: Full event envelope as JSON.
        created_at: Write time.
        published_at: Time Kafka acknowledged the event, ``None`` before.
        trace_context: W3C trace context headers of the writing span, empty when untraced.
    """

    __tablename__ = "outbox"
    __table_args__ = (
        Index(
            "ix_outbox_unpublished",
            "id",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    topic: Mapped[str] = mapped_column(String(128))
    event_type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[str] = mapped_column(String(64))
    envelope: Mapped[dict[str, Any]]
    created_at: Mapped[datetime]
    published_at: Mapped[datetime | None]
    trace_context: Mapped[dict[str, str]] = mapped_column(JSONB, server_default=text("'{}'"))


class ProcessedEvent(Base):
    """Event already handled by a consumer group.

    Attributes:
        consumer: Consumer group name.
        event_id: Envelope event id.
        processed_at: Handling time.
    """

    __tablename__ = "processed_events"

    consumer: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    processed_at: Mapped[datetime]


class UsageDaily(Base):
    """Model usage summed per UTC day, profile and model.

    Attributes:
        day: UTC day.
        profile: Model profile key.
        model: Model identifier.
        requests: Model requests.
        tokens_in: Prompt tokens.
        tokens_out: Completion tokens.
        cost_usd: Estimated cost in US dollars from the configured prices.
    """

    __tablename__ = "usage_daily"

    day: Mapped[date] = mapped_column(primary_key=True)
    profile: Mapped[str] = mapped_column(String(32), primary_key=True)
    model: Mapped[str] = mapped_column(Text, primary_key=True)
    requests: Mapped[int] = mapped_column(BigInteger)
    tokens_in: Mapped[int] = mapped_column(BigInteger)
    tokens_out: Mapped[int] = mapped_column(BigInteger)
    cost_usd: Mapped[float] = mapped_column(Float)


class AuditEntry(Base):
    """Immutable record of one event.

    Attributes:
        id: Autoincrement identifier.
        event_id: Envelope event id.
        event_type: Event name.
        aggregate_id: Book or job identifier.
        correlation_id: Workflow id or request origin.
        occurred_at: Time of the change.
        payload: Event payload.
        recorded_at: Time the audit consumer stored the entry.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_event_type", "event_type"),
        Index("ix_audit_log_aggregate_id", "aggregate_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    event_type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[str] = mapped_column(String(64))
    correlation_id: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime]
    payload: Mapped[dict[str, Any]]
    recorded_at: Mapped[datetime]


class MemoryEntry(Base):
    """Reviewed translation of a block with the embedding of its source text.

    Attributes:
        id: Autoincrement identifier.
        book_id: Owning book.
        block_id: Block identifier in the render IR.
        source_text: Source text with placeholders.
        target_text: Translation with placeholders.
        embedding: Embedding of the source text.
        model: Embedding model identifier.
        updated_at: Last change time.
    """

    __tablename__ = "translation_memory"
    __table_args__ = (
        UniqueConstraint("book_id", "block_id"),
        Index(
            "ix_translation_memory_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    block_id: Mapped[str] = mapped_column(String(64))
    source_text: Mapped[str] = mapped_column(Text)
    target_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    model: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime]
