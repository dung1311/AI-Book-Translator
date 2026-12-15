"""BookDocument IR schemas written to ``source.ir.json``."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from abt_contracts.ir.common import PageNumber, Ratio, SourceInfo, StrictModel

BOOK_SCHEMA_VERSION = "1.3"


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
    TOC = "toc"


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


class StyleMark(StrictModel):
    """Italic, bold or code text wrapped by a paired placeholder ``<mN>...</mN>``.

    Code text is printed in a monospace font and is never translated.

    Attributes:
        kind: Style kind.
    """

    kind: Literal["italic", "bold", "code"]


class LinkMark(StrictModel):
    """Link text wrapped by a paired placeholder ``<mN>...</mN>``.

    Attributes:
        kind: Always ``link``.
        href: Target URI of an external link.
        page: 1-based target page of an internal link.
        point: Target point ``(x, y)`` of an internal link in displayed page coordinates.
    """

    kind: Literal["link"]
    href: str | None
    page: Annotated[int, Field(ge=1)] | None
    point: tuple[float, float] | None

    @model_validator(mode="after")
    def _check_target(self) -> "LinkMark":
        """Require either ``href`` or both ``page`` and ``point``.

        Returns:
            The validated mark.

        Raises:
            ValueError: If the target is missing or mixes external and internal fields.
        """
        external = self.href is not None and self.page is None and self.point is None
        internal = self.href is None and self.page is not None and self.point is not None
        if not (external or internal):
            raise ValueError("A link needs either href or both page and point")
        return self


class FootnoteRefMark(StrictModel):
    """Footnote marker replaced by a self-closing placeholder ``<fnN/>``.

    Attributes:
        kind: Always ``footnote_ref``.
        label: Marker text as printed, e.g. ``4`` or ``*``.
    """

    kind: Literal["footnote_ref"]
    label: Annotated[str, Field(min_length=1)]


class MathMark(StrictModel):
    """Inline formula replaced by a self-closing placeholder ``<xN/>``.

    Attributes:
        kind: Always ``math``.
        source: Formula text as extracted from the PDF text layer.
        boxes: Regions of the formula.
    """

    kind: Literal["math"]
    source: str
    boxes: Annotated[list[Box], Field(min_length=1)]


Mark = Annotated[StyleMark | LinkMark | FootnoteRefMark | MathMark, Field(discriminator="kind")]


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
        marks: Placeholder name (``m1``, ``fn2``, ``x3``) to mark for every placeholder in
            ``text``.
        footnote_label: Number printed at the start of a ``footnote`` block.
    """

    id: str
    seq: Annotated[int, Field(ge=1)]
    type: BlockType
    text: str
    layout: BlockLayout
    table: TableContent | None = None
    marks: dict[str, Mark] = Field(default_factory=dict)
    footnote_label: str | None = None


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
