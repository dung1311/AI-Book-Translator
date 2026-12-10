"""SQLAlchemy ORM models."""

from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base of all ORM models."""


class Book(Base):
    """A PDF book and the state of its translation job.

    Attributes:
        id: Hex identifier, also the name of the book's data directory.
        title: Display title.
        author: Display author, empty when unknown.
        file_name: Original PDF file name.
        size_bytes: PDF size in bytes.
        page_count: Number of PDF pages.
        has_text_layer: Whether the PDF has extractable text.
        genre: Genre value of ``abt_contracts.ir.translation.Genre``.
        source_lang: Source language name used in prompts.
        profile: Model profile key of the app settings.
        model: Model identifier used for translation.
        status: Job status value of ``abt_api.jobs.JobStatus``.
        step: Pipeline step value of ``abt_api.jobs.JobStep``, or ``None``.
        progress_done: Finished units of the current step.
        progress_total: Total units of the current step, 0 when unknown.
        step_started_at: Start time of the current step.
        message: Last error or status message, empty when none.
        translated_count: Translated blocks of the last render IR.
        failed_count: Failed blocks of the last render IR.
        review_count: Blocks flagged for review in the last render IR.
        created_at: Creation time.
        updated_at: Last change time.
    """

    __tablename__ = "books"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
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
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class BlockRevision(Base):
    """One change of a block translation.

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


class GlossaryTerm(Base):
    """Required translation of a term in one book.

    Attributes:
        id: Autoincrement identifier.
        book_id: Owning book.
        source: Term in the source language.
        target: Required translation.
        created_at: Creation time.
        updated_at: Last change time.
    """

    __tablename__ = "glossary_terms"
    __table_args__ = (UniqueConstraint("book_id", "source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(Text)
    target: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class Setting(Base):
    """Application setting stored as JSON text.

    Attributes:
        key: Setting name.
        value: JSON-encoded value.
    """

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
