"""BookDocument IR schemas written to ``source.ir.json``."""

from enum import StrEnum
from typing import Annotated

from pydantic import Field

from abt_contracts.ir.common import PageNumber, Ratio, SourceInfo, StrictModel

BOOK_SCHEMA_VERSION = "1.1"


class BlockType(StrEnum):
    """Kind of content block."""

    CHAPTER = "chapter"
    SECTION = "section"
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST = "list"
    LIST_ITEM = "list_item"
    TABLE = "table"
    FIGURE = "figure"
    CAPTION = "caption"
    FOOTNOTE = "footnote"
    EQUATION = "equation"
    CODE = "code"
    PAGE_HEADER = "page_header"
    PAGE_FOOTER = "page_footer"


class Box(StrictModel):
    """Region of a block on one page.

    Attributes:
        page: 1-based page number.
        bbox: ``(x0, y0, x1, y1)`` in points, top-left origin, displayed (rotated) page.
    """

    page: PageNumber
    bbox: tuple[float, float, float, float]


class BlockLayout(StrictModel):
    """Placement of a block in the source PDF.

    Attributes:
        boxes: Regions in reading order; a block split across columns or pages has several.
        confidence: Lowest layout model confidence among the block's regions.
    """

    boxes: Annotated[list[Box], Field(min_length=1)]
    confidence: Ratio


class TableCell(StrictModel):
    """Cell of a recognised table.

    Attributes:
        text: Cell text; mathematical expressions are LaTeX wrapped in ``$...$``.
        header: Whether the cell is a header cell.
        row_span: Number of rows the cell spans.
        col_span: Number of columns the cell spans.
    """

    text: str
    header: bool
    row_span: Annotated[int, Field(ge=1)]
    col_span: Annotated[int, Field(ge=1)]


class TableContent(StrictModel):
    """Structure of a table recognised from its image.

    Attributes:
        rows: Table rows, each a list of cells; empty when recognition produced no
            valid table.
        verified: Whether the recognised text matches the PDF text layer within the
            configured thresholds.
        precision: Share of recognised words found in the PDF text layer.
        recall: Share of PDF text-layer words found in the recognised text.
    """

    rows: list[list[TableCell]]
    verified: bool
    precision: Ratio
    recall: Ratio


class Block(StrictModel):
    """Content block of a book.

    Attributes:
        id: Stable identifier, ``b_`` followed by the zero-padded sequence number.
        seq: 1-based position in reading order.
        type: Block kind.
        text: Source text; empty for figures and tables.
        layout: Placement in the source PDF.
        table: Table structure; set only for blocks of type ``table``.
    """

    id: str
    seq: Annotated[int, Field(ge=1)]
    type: BlockType
    text: str
    layout: BlockLayout
    table: TableContent | None = None


class ExtractorInfo(StrictModel):
    """Extractor that produced a document.

    Attributes:
        backend: Backend name.
        version: Version of the ``abt-extraction`` distribution.
    """

    backend: str
    version: str


class BookDocument(StrictModel):
    """Source structure and text of a book.

    Attributes:
        schema_version: IR schema version.
        source: Identity of the source PDF.
        page_count: Number of pages in the source PDF.
        extractor: Extractor that produced the document.
        blocks: Blocks in reading order.
    """

    schema_version: str
    source: SourceInfo
    page_count: PageNumber
    extractor: ExtractorInfo
    blocks: list[Block]
