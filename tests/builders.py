"""Shared builders of IR objects for the test suite."""

from abt_contracts.ir.book import (
    BOOK_SCHEMA_VERSION,
    Block,
    BlockLayout,
    BlockType,
    BookDocument,
    Box,
    ExtractorInfo,
    Mark,
)
from abt_contracts.ir.common import SourceInfo


def make_block(
    seq: int,
    text: str,
    block_type: BlockType = BlockType.PARAGRAPH,
    marks: dict[str, Mark] | None = None,
    page: int = 1,
) -> Block:
    """Return a block with one box on a page.

    Args:
        seq: 1-based position in reading order.
        text: Block text with placeholders.
        block_type: Block kind.
        marks: Marks of the placeholders in ``text``.
        page: Page of the block's box.

    Returns:
        The block.
    """
    return Block(
        id=f"b_{seq:06d}",
        seq=seq,
        type=block_type,
        text=text,
        layout=BlockLayout(boxes=[Box(page=page, bbox=(0.0, 0.0, 100.0, 20.0))], confidence=1.0),
        marks=marks or {},
    )


def make_document(blocks: list[Block]) -> BookDocument:
    """Return a book document holding blocks.

    Args:
        blocks: Blocks in reading order.

    Returns:
        The document.
    """
    pages = max((box.page for block in blocks for box in block.layout.boxes), default=1)
    return BookDocument(
        schema_version=BOOK_SCHEMA_VERSION,
        source=SourceInfo(file_name="book.pdf", sha256="0" * 64, size_bytes=1),
        page_count=pages,
        extractor=ExtractorInfo(backend="test", version="0"),
        blocks=blocks,
    )
