"""Reading and writing the render IR of a book."""

import os
import threading
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from abt_contracts.ir.book import BookDocument
from abt_contracts.ir.translation import BlockTranslation, RenderDocument, TranslationStatus
from abt_rendering.render import load_render_ir
from abt_storage.models import BlockRevision
from abt_translation.translator import load_source_ir

MANUAL = "manual"
RETRANSLATE = "retranslate"
_TMP_SUFFIX = ".tmp"


def now() -> datetime:
    """Return the current UTC time without time zone information."""
    return datetime.now(UTC).replace(tzinfo=None)


class BookLocks:
    """One lock per book guarding read-modify-write of its render IR."""

    def __init__(self) -> None:
        """Create an empty lock table."""
        self._guard = threading.Lock()
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def get(self, book_id: str) -> threading.Lock:
        """Return the lock of a book."""
        with self._guard:
            return self._locks[book_id]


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


def read_render_ir(path: Path) -> RenderDocument:
    """Read a render IR file.

    Raises:
        RenderInputError: If the file cannot be read or is invalid.
    """
    return load_render_ir(path)


def read_source_ir(path: Path) -> BookDocument:
    """Read a source IR file.

    Raises:
        SourceIrError: If the file cannot be read or is invalid.
    """
    return load_source_ir(path)


def write_render_ir(path: Path, document: RenderDocument) -> None:
    """Write a render IR file atomically.

    Args:
        path: Destination path.
        document: Render document.
    """
    temporary = path.with_suffix(path.suffix + _TMP_SUFFIX)
    temporary.write_text(document.model_dump_json(indent=2), encoding="utf-8")
    os.replace(temporary, path)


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
