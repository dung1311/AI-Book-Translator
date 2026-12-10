"""Review operations on the translated blocks of a book."""

import base64

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from abt_api.errors import ConflictError, InvalidRequestError, NotFoundError
from abt_api.files import BookFiles, DataLayout
from abt_api.jobs import apply_retranslations
from abt_api.services.documents import (
    MANUAL,
    BookLocks,
    counts,
    manual_texts,
    manual_translation,
    now,
    read_render_ir,
    read_source_ir,
    replace_translations,
    write_render_ir,
)
from abt_api.services.translation import TranslatorFactory
from abt_contracts.ir.book import Box
from abt_contracts.ir.rendering import RenderSettings
from abt_contracts.ir.translation import (
    BlockTranslation,
    RenderBlock,
    RenderDocument,
    TranslationStatus,
)
from abt_rendering.crops import PdfCropper
from abt_storage.models import BlockRevision, Book
from abt_translation.validation.placeholders import placeholder_error, restore_tag_case

_DATA_URL_SEPARATOR = ","


def find_block(document: RenderDocument, block_id: str) -> RenderBlock:
    """Return a block of a render IR.

    Raises:
        NotFoundError: If the block does not exist.
    """
    for block in document.blocks:
        if block.id == block_id:
            return block
    raise NotFoundError(f"Block {block_id} not found")


class ReviewService:
    """Read, edit and retranslate the blocks of a translated book."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        layout: DataLayout,
        locks: BookLocks,
        translators: TranslatorFactory,
        render_settings: RenderSettings,
    ) -> None:
        """Create the service.

        Args:
            sessions: Database session factory.
            layout: Data directory layout.
            locks: Render IR locks.
            translators: Translator factory.
            render_settings: Render settings for image crops.
        """
        self._sessions = sessions
        self._layout = layout
        self._locks = locks
        self._translators = translators
        self._render = render_settings

    def files(self, book_id: str) -> BookFiles:
        """Return the files of a book that has a render IR.

        Raises:
            ConflictError: If the book has not been translated yet.
        """
        files = self._layout.book(book_id)
        if not files.render_ir.exists():
            raise ConflictError(f"Book {book_id} has no translation yet")
        return files

    def document(self, book_id: str) -> RenderDocument:
        """Return the render IR of a book.

        Raises:
            ConflictError: If the book has not been translated yet.
        """
        files = self.files(book_id)
        with self._locks.get(book_id):
            return read_render_ir(files.render_ir)

    def manual_blocks(self, book_id: str) -> set[str]:
        """Return the ids of blocks whose current translation is a manual edit."""
        with self._sessions() as session:
            return set(manual_texts(session, book_id))

    def edit(self, book_id: str, block_id: str, text: str) -> BlockTranslation:
        """Replace the translation of a text block with a manual edit.

        Args:
            book_id: Book identifier.
            block_id: Block identifier.
            text: New translation with the source placeholders.

        Returns:
            The stored translation.

        Raises:
            ConflictError: If the book has no translation yet.
            NotFoundError: If the block does not exist.
            InvalidRequestError: If the block is a table, the text is empty, or the
                placeholders do not match the source.
        """
        files = self.files(book_id)
        with self._locks.get(book_id):
            document = read_render_ir(files.render_ir)
            block = find_block(document, block_id)
            if block.table is not None or block.translation.status == TranslationStatus.SKIPPED:
                raise InvalidRequestError(f"Block {block_id} cannot be edited as text")
            text = restore_tag_case(block.text, text.strip())
            if not text:
                raise InvalidRequestError("Translation must not be empty")
            error = placeholder_error(block.text, text)
            if error is not None:
                raise InvalidRequestError(f"Formatting tags do not match the source: {error}")
            translation = manual_translation(text)
            updated = replace_translations(document, {block_id: translation})
            write_render_ir(files.render_ir, updated)
        total = counts(updated)
        with self._sessions.begin() as session:
            session.add(
                BlockRevision(
                    book_id=book_id,
                    block_id=block_id,
                    kind=MANUAL,
                    previous_text=block.translation.text,
                    text=text,
                    note="",
                    created_at=now(),
                )
            )
            book = session.get(Book, book_id)
            if book is not None:
                book.translated_count = total.translated
                book.failed_count = total.failed
                book.review_count = total.review
                book.updated_at = now()
        return translation

    def retranslate(self, book: Book, block_id: str, note: str) -> BlockTranslation:
        """Translate one block again without the cache.

        Args:
            book: Book of the block.
            block_id: Block identifier.
            note: Revision note.

        Returns:
            The new translation.

        Raises:
            ConflictError: If the book has no translation yet.
            NotFoundError: If the block does not exist.
            ProviderError: If the model endpoint fails.
        """
        files = self.files(book.id)
        document = read_source_ir(files.source_ir)
        if all(block.id != block_id for block in document.blocks):
            raise NotFoundError(f"Block {block_id} not found")
        with self._translators.open(book) as translator:
            results = translator.translate_blocks(document, [block_id], use_cache=False)
        apply_retranslations(self._sessions, self._locks, files, book.id, results, note)
        return results[block_id]

    def history(self, book_id: str, block_id: str) -> list[BlockRevision]:
        """Return the revisions of a block, newest first."""
        with self._sessions() as session:
            return list(
                session.scalars(
                    select(BlockRevision)
                    .where(BlockRevision.book_id == book_id, BlockRevision.block_id == block_id)
                    .order_by(BlockRevision.id.desc())
                )
            )

    def image(self, book_id: str, boxes: list[Box], padding_pt: float) -> bytes:
        """Return a PNG crop of source PDF regions on their first page.

        Args:
            book_id: Book identifier.
            boxes: Regions to crop.
            padding_pt: Padding around the regions in points.

        Returns:
            PNG bytes.

        Raises:
            NotFoundError: If the regions produce no image.
        """
        files = self._layout.book(book_id)
        with PdfCropper(files.source_pdf, self._render.image_dpi) as cropper:
            crops = cropper.crop(boxes, padding_pt)
        if not crops:
            raise NotFoundError("No image for these regions")
        return base64.b64decode(crops[0].data_url.split(_DATA_URL_SEPARATOR, 1)[1])

    def block_image(self, book_id: str, block_id: str) -> bytes:
        """Return a PNG crop of a figure or equation block."""
        block = find_block(self.document(book_id), block_id)
        return self.image(book_id, block.layout.boxes, self._render.figure_padding_pt)

    def mark_image(self, book_id: str, block_id: str, mark_name: str) -> bytes:
        """Return a PNG crop of an inline formula mark.

        Raises:
            NotFoundError: If the block or a formula mark of that name does not exist.
        """
        block = find_block(self.document(book_id), block_id)
        mark = block.marks.get(mark_name)
        if mark is None or mark.kind != "math":
            raise NotFoundError(f"Formula {mark_name} not found in {block_id}")
        return self.image(book_id, mark.boxes, self._render.inline_math_padding_pt)
