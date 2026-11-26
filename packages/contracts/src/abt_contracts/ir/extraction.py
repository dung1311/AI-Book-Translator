"""Intermediate extraction results exchanged between extractor backends and assembly."""

from abt_contracts.ir.book import BlockLayout, BlockType
from abt_contracts.ir.common import PageNumber, StrictModel


class ExtractedBlock(StrictModel):
    """Block produced by a backend before sequence numbers are assigned.

    Attributes:
        type: Block kind.
        text: Source text; empty for figures and tables.
        layout: Placement in the source PDF.
    """

    type: BlockType
    text: str
    layout: BlockLayout


class BatchExtraction(StrictModel):
    """Blocks extracted from a contiguous page range.

    Attributes:
        first_page: First 1-based page of the range.
        last_page: Last 1-based page of the range, inclusive.
        blocks: Blocks in reading order.
    """

    first_page: PageNumber
    last_page: PageNumber
    blocks: list[ExtractedBlock]
