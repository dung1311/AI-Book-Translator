"""Review operations on the translated blocks of a book."""

import base64

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.events import API_ORIGIN
from abt_contracts.ir.book import Box
from abt_contracts.ir.rendering import RenderSettings
from abt_contracts.ir.translation import (
    BlockTranslation,
    RenderBlock,
    RenderDocument,
    TranslationStatus,
)
from abt_library.errors import InvalidRequestError, NotFoundError
from abt_library.services.documents import (
    MANUAL,
    RETRANSLATE,
    BookStore,
    manual_texts,
    manual_translation,
    now,
    replace_translations,
)
from abt_rendering.crops import PdfCropper
from abt_storage.models import BlockRevision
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


def apply_retranslations(
    books: BookStore,
    book_id: str,
    results: dict[str, BlockTranslation],
    note: str,
    correlation_id: str,
) -> None:
    """Write new block translations into the render IR and record revisions.

    Args:
        books: Book store.
        book_id: Book identifier.
        results: New translation per block id.
        note: Revision note.
        correlation_id: Workflow id of the change.
    """
    stamp = now()
    revisions: list[BlockRevision] = []

    def update(current: RenderDocument | None) -> RenderDocument:
        if current is None:
            raise NotFoundError(f"Book {book_id} has no translation yet")
        previous = {block.id: block.translation.text for block in current.blocks}
        revisions.extend(
            BlockRevision(
                book_id=book_id,
                block_id=block_id,
                kind=RETRANSLATE,
                previous_text=previous.get(block_id),
                text=translation.text,
                note=note,
                created_at=stamp,
            )
            for block_id, translation in results.items()
        )
        return replace_translations(current, results)

    books.write_render(book_id, update, revisions, correlation_id)


class ReviewService:
    """Read and edit the blocks of a translated book."""

    def __init__(
        self, sessions: sessionmaker[Session], books: BookStore, render_settings: RenderSettings
    ) -> None:
        """Create the service.

        Args:
            sessions: Database session factory.
            books: Book store.
            render_settings: Render settings for image crops.
        """
        self._sessions = sessions
        self._books = books
        self._render = render_settings

    @property
    def render_settings(self) -> RenderSettings:
        """Render settings of the service."""
        return self._render

    def document(self, book_id: str) -> RenderDocument:
        """Return the render IR of a book.

        Raises:
            NotFoundError: If the book does not exist.
            ConflictError: If the book has not been translated yet.
        """
        return self._books.render_document(self._books.get(book_id))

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
        self.document(book_id)
        revisions: list[BlockRevision] = []
        stored: list[BlockTranslation] = []

        def update(current: RenderDocument | None) -> RenderDocument:
            if current is None:
                raise NotFoundError(f"Book {book_id} has no translation yet")
            block = find_block(current, block_id)
            if block.table is not None or block.translation.status == TranslationStatus.SKIPPED:
                raise InvalidRequestError(f"Block {block_id} cannot be edited as text")
            cleaned = restore_tag_case(block.text, text.strip())
            if not cleaned:
                raise InvalidRequestError("Translation must not be empty")
            error = placeholder_error(block.text, cleaned)
            if error is not None:
                raise InvalidRequestError(f"Formatting tags do not match the source: {error}")
            translation = manual_translation(cleaned)
            stored.append(translation)
            revisions.append(
                BlockRevision(
                    book_id=book_id,
                    block_id=block_id,
                    kind=MANUAL,
                    previous_text=block.translation.text,
                    text=cleaned,
                    note="",
                    created_at=now(),
                )
            )
            return replace_translations(current, {block_id: translation})

        self._books.write_render(book_id, update, revisions, API_ORIGIN)
        return stored[0]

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
        with PdfCropper(self._books.source_pdf(book_id), self._render.image_dpi) as cropper:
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
