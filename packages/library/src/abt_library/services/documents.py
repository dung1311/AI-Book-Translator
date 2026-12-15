"""Book rows, their source IR and the snapshots of their render IR."""

import tempfile
import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from abt_contracts.events import Envelope, TranslationEdited, make_event
from abt_contracts.ir.book import BookDocument
from abt_contracts.ir.translation import BlockTranslation, RenderDocument, TranslationStatus
from abt_library import keys
from abt_library.errors import ConflictError, NotFoundError
from abt_library.infrastructure import Infrastructure
from abt_rendering.render import load_render_ir
from abt_storage.models import BlockRevision, Book
from abt_storage.outbox import add_events
from abt_translation.translator import load_source_ir

MANUAL = "manual"
RETRANSLATE = "retranslate"

RenderUpdate = Callable[[RenderDocument | None], RenderDocument]


def now() -> datetime:
    """Return the current UTC time without time zone information."""
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class Counts:
    """Block counts of a render IR.

    Attributes:
        translated: Translated blocks.
        failed: Failed blocks.
        review: Translated blocks flagged for review.
    """

    translated: int
    failed: int
    review: int


def counts(document: RenderDocument) -> Counts:
    """Count translated, failed and flagged blocks of a render IR."""
    translated = failed = review = 0
    for block in document.blocks:
        status = block.translation.status
        translated += status == TranslationStatus.TRANSLATED
        failed += status == TranslationStatus.FAILED
        review += status == TranslationStatus.TRANSLATED and bool(block.translation.review)
    return Counts(translated=translated, failed=failed, review=review)


def replace_translations(
    document: RenderDocument, translations: dict[str, BlockTranslation]
) -> RenderDocument:
    """Return a render IR with some block translations replaced.

    Args:
        document: Render document.
        translations: New translation per block id.

    Returns:
        Updated render document.
    """
    blocks = [
        block.model_copy(update={"translation": translations[block.id]})
        if block.id in translations
        else block
        for block in document.blocks
    ]
    return document.model_copy(update={"blocks": blocks})


def manual_texts(session: Session, book_id: str) -> dict[str, str]:
    """Return the text of blocks whose latest revision is a manual edit.

    Args:
        session: Database session.
        book_id: Book identifier.

    Returns:
        Manually edited text per block id.
    """
    rows = session.scalars(
        select(BlockRevision).where(BlockRevision.book_id == book_id).order_by(BlockRevision.id)
    )
    latest: dict[str, BlockRevision] = {}
    for row in rows:
        latest[row.block_id] = row
    return {
        block_id: row.text
        for block_id, row in latest.items()
        if row.kind == MANUAL and row.text is not None
    }


def manual_translation(text: str) -> BlockTranslation:
    """Return the translation record of a manually edited text block."""
    return BlockTranslation(status=TranslationStatus.TRANSLATED, text=text)


class BookStore:
    """Read and change books, publishing a library event after each change."""

    def __init__(self, infra: Infrastructure, source_cache_size: int) -> None:
        """Create the store.

        Args:
            infra: Backing service clients.
            source_cache_size: Parsed source documents kept in memory, least recently
                used first out.
        """
        self._infra = infra
        self._source_cache_size = source_cache_size
        self._sources: OrderedDict[str, BookDocument] = OrderedDict()
        self._sources_lock = threading.Lock()

    def get(self, book_id: str) -> Book:
        """Load a book.

        Raises:
            NotFoundError: If the book does not exist.
        """
        with self._infra.sessions() as session:
            book = session.get(Book, book_id)
        if book is None:
            raise NotFoundError(f"Book {book_id} not found")
        return book

    def update(self, book_id: str, *, events: Sequence[Envelope] = (), **fields: object) -> None:
        """Set fields of a book row if the book still exists, and publish the change.

        Args:
            book_id: Book identifier.
            events: Outbox events written in the same transaction.
            **fields: Column values to set.
        """
        with self._infra.sessions.begin() as session:
            book = session.get(Book, book_id)
            if book is None:
                return
            for name, value in fields.items():
                setattr(book, name, value)
            book.updated_at = now()
            add_events(session, events)
        self._infra.events.publish(book_id)

    def source_pdf(self, book_id: str) -> Path:
        """Return the local copy of a book's PDF."""
        return self._infra.objects.path(keys.source_pdf(book_id))

    def source_document(self, book: Book) -> BookDocument:
        """Return the source IR of a book.

        Raises:
            ConflictError: If the book has not been extracted yet.
            SourceIrError: If the stored IR is invalid.
        """
        key = book.source_ir_key
        if key is None:
            raise ConflictError(f"Book {book.id} has not been extracted yet")
        with self._sources_lock:
            document = self._sources.get(key)
            if document is not None:
                self._sources.move_to_end(key)
                return document
        document = load_source_ir(self._infra.objects.path(key))
        with self._sources_lock:
            self._sources[key] = document
            self._sources.move_to_end(key)
            while len(self._sources) > self._source_cache_size:
                self._sources.popitem(last=False)
        return document

    def render_document(self, book: Book) -> RenderDocument:
        """Return the current render IR of a book.

        Raises:
            ConflictError: If the book has not been translated yet.
            RenderInputError: If the stored IR is invalid.
        """
        if book.render_ir_key is None:
            raise ConflictError(f"Book {book.id} has no translation yet")
        return load_render_ir(self._infra.objects.path(book.render_ir_key))

    def write_render(
        self,
        book_id: str,
        update: RenderUpdate,
        revisions: list[BlockRevision],
        correlation_id: str = "",
    ) -> RenderDocument:
        """Replace a book's render IR with a new snapshot under a row lock.

        A ``TranslationEdited`` event is written for each revision.

        Args:
            book_id: Book identifier.
            update: Builds the new render IR from the current one (``None`` when the
                book has none yet).
            revisions: Revision rows recorded in the same transaction.
            correlation_id: Workflow id or request origin of the events.

        Returns:
            The new render IR.

        Raises:
            NotFoundError: If the book does not exist.
        """
        with self._infra.sessions.begin() as session:
            book = session.scalars(
                select(Book).where(Book.id == book_id).with_for_update()
            ).one_or_none()
            if book is None:
                raise NotFoundError(f"Book {book_id} not found")
            current = (
                None
                if book.render_ir_key is None
                else load_render_ir(self._infra.objects.path(book.render_ir_key))
            )
            document = update(current)
            key = keys.new_render_ir(book_id)
            with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False, encoding="utf-8"
            ) as handle:
                handle.write(document.model_dump_json())
                local = Path(handle.name)
            self._infra.store.put_file(key, local, keys.JSON_TYPE)
            self._infra.objects.add(key, local)
            total = counts(document)
            book.render_ir_key = key
            book.translated_count = total.translated
            book.failed_count = total.failed
            book.review_count = total.review
            book.updated_at = now()
            sources = {block.id: block.text for block in document.blocks}
            for revision in revisions:
                session.add(revision)
            add_events(
                session,
                [
                    make_event(
                        TranslationEdited(
                            block_id=revision.block_id,
                            kind=revision.kind,
                            source_text=sources.get(revision.block_id, ""),
                            previous_text=revision.previous_text,
                            text=revision.text,
                            note=revision.note,
                        ),
                        book_id,
                        correlation_id,
                    )
                    for revision in revisions
                ],
            )
        self._infra.events.publish(book_id)
        return document
