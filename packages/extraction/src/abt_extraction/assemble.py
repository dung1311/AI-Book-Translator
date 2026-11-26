"""Assembly of page batches into a BookDocument."""

from importlib.metadata import version

from abt_contracts.ir.book import BOOK_SCHEMA_VERSION, Block, BookDocument, ExtractorInfo
from abt_contracts.ir.common import SourceInfo
from abt_contracts.ir.extraction import BatchExtraction
from abt_extraction.errors import AssemblyError

_DISTRIBUTION_NAME = "abt-extraction"
_BLOCK_ID_PREFIX = "b_"
_MIN_BLOCK_ID_DIGITS = 6


def assemble(
    source: SourceInfo, page_count: int, batches: list[BatchExtraction], backend: str
) -> BookDocument:
    """Concatenate page batches into a document and assign block ids and sequence numbers.

    Args:
        source: Identity of the source PDF.
        page_count: Number of pages in the source PDF.
        batches: Batches sorted by ``first_page``.
        backend: Name of the backend that produced the batches.

    Returns:
        The assembled document.

    Raises:
        AssemblyError: If the batches are not contiguous, overlap, or do not cover
            pages 1 to ``page_count``.
    """
    expected_first = 1
    for batch in batches:
        if batch.first_page != expected_first or batch.last_page < batch.first_page:
            raise AssemblyError(
                f"Batch {batch.first_page}-{batch.last_page} "
                f"does not start at page {expected_first}"
            )
        expected_first = batch.last_page + 1
    if expected_first != page_count + 1:
        raise AssemblyError(f"Batches cover pages 1-{expected_first - 1} of {page_count}")

    extracted = [block for batch in batches for block in batch.blocks]
    digits = max(_MIN_BLOCK_ID_DIGITS, len(str(len(extracted))))
    blocks = [
        Block(
            id=f"{_BLOCK_ID_PREFIX}{seq:0{digits}d}",
            seq=seq,
            type=block.type,
            text=block.text,
            layout=block.layout,
            table=block.table,
            marks=block.marks,
            footnote_label=block.footnote_label,
        )
        for seq, block in enumerate(extracted, start=1)
    ]
    return BookDocument(
        schema_version=BOOK_SCHEMA_VERSION,
        source=source,
        page_count=page_count,
        extractor=ExtractorInfo(backend=backend, version=version(_DISTRIBUTION_NAME)),
        blocks=blocks,
    )
