"""Intermediate extraction results exchanged between extractor backends and assembly."""

from pydantic import Field

from abt_contracts.ir.book import BlockLayout, BlockType, Mark, TableContent
from abt_contracts.ir.common import PageNumber, StrictModel


class ExtractedBlock(StrictModel):
    """Block produced by a backend before sequence numbers are assigned.

    Attributes:
        type: Block kind.
        text: Source text; empty for figures and tables.
        layout: Placement in the source PDF.
        table: Table structure; set only for blocks of type ``table``.
        marks: Placeholder name to mark for every placeholder in ``text``.
        footnote_label: Number printed at the start of a ``footnote`` block.
    """

    type: BlockType
    text: str
    layout: BlockLayout
    table: TableContent | None = None
    marks: dict[str, Mark] = Field(default_factory=dict)
    footnote_label: str | None = None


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
