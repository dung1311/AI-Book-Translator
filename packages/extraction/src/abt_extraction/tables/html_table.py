"""Strict parsing of a single HTML table into table cells."""

from html.parser import HTMLParser

from abt_contracts.ir.book import TableCell

_SECTION_TAGS = frozenset({"thead", "tbody"})
_CELL_TAGS = frozenset({"th", "td"})
_INLINE_TAGS = frozenset({"b", "i", "em", "strong", "sup", "sub", "span"})
_LINE_BREAK_TAG = "br"
_SPAN_ATTRIBUTES = ("rowspan", "colspan")


class InvalidTableHtmlError(ValueError):
    """Raised when a reply does not contain exactly one well-formed HTML table."""


class _TableParser(HTMLParser):
    """Collect rows and cells of the single ``<table>`` element in a document."""

    def __init__(self) -> None:
        """Create an empty parser."""
        super().__init__(convert_charrefs=True)
        self.table_count = 0
        self.rows: list[list[TableCell]] = []
        self._in_table = False
        self._in_thead = False
        self._cell_parts: list[str] | None = None
        self._cell_header = False
        self._cell_spans = (1, 1)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Track structure tags and validate tags inside the table.

        Args:
            tag: Lower-case tag name.
            attrs: Tag attributes.

        Raises:
            InvalidTableHtmlError: On nested tables, misplaced or unknown tags, or bad spans.
        """
        if tag == "table":
            if self._in_table:
                raise InvalidTableHtmlError("Nested <table> element")
            self.table_count += 1
            self._in_table = True
            return
        if not self._in_table:
            return
        if tag in _SECTION_TAGS:
            self._in_thead = tag == "thead"
        elif tag == "tr":
            if self._cell_parts is not None:
                raise InvalidTableHtmlError("<tr> inside a cell")
            self.rows.append([])
        elif tag in _CELL_TAGS:
            if not self.rows or self._cell_parts is not None:
                raise InvalidTableHtmlError(f"<{tag}> outside a row or inside another cell")
            self._cell_parts = []
            self._cell_header = tag == "th" or self._in_thead
            self._cell_spans = _parse_spans(attrs)
        elif tag == _LINE_BREAK_TAG:
            if self._cell_parts is not None:
                self._cell_parts.append(" ")
        elif tag not in _INLINE_TAGS or self._cell_parts is None:
            raise InvalidTableHtmlError(f"Unexpected <{tag}> in table")

    def handle_endtag(self, tag: str) -> None:
        """Close cells, sections and the table.

        Args:
            tag: Lower-case tag name.
        """
        if not self._in_table:
            return
        if tag in _CELL_TAGS and self._cell_parts is not None:
            row_span, col_span = self._cell_spans
            self.rows[-1].append(
                TableCell(
                    text=" ".join("".join(self._cell_parts).split()),
                    header=self._cell_header,
                    row_span=row_span,
                    col_span=col_span,
                )
            )
            self._cell_parts = None
        elif tag == "thead":
            self._in_thead = False
        elif tag == "table":
            self._in_table = False

    def handle_data(self, data: str) -> None:
        """Append text to the open cell.

        Args:
            data: Text content.
        """
        if self._cell_parts is not None:
            self._cell_parts.append(data)


def _parse_spans(attrs: list[tuple[str, str | None]]) -> tuple[int, int]:
    """Read ``rowspan`` and ``colspan`` attributes of a cell.

    Args:
        attrs: Cell attributes.

    Returns:
        ``(row_span, col_span)``, each 1 when absent.

    Raises:
        InvalidTableHtmlError: If a span is not an integer of at least 1.
    """
    values = dict(attrs)
    spans: list[int] = []
    for name in _SPAN_ATTRIBUTES:
        raw = values.get(name)
        if raw is None:
            spans.append(1)
            continue
        if not raw.strip().isdigit() or int(raw) < 1:
            raise InvalidTableHtmlError(f"Invalid {name}={raw!r}")
        spans.append(int(raw))
    return spans[0], spans[1]


def _check_rectangular(rows: list[list[TableCell]]) -> None:
    """Check that rows and spans form a rectangular grid.

    Args:
        rows: Parsed rows.

    Raises:
        InvalidTableHtmlError: If the table is empty, a row has no cells, a span leaves
            the table, cells overlap, or rows have different widths.
    """
    if not rows or any(not row for row in rows):
        raise InvalidTableHtmlError("Table has no rows or an empty row")
    occupied: set[tuple[int, int]] = set()
    widths: list[int] = []
    for row_index, row in enumerate(rows):
        column = 0
        for cell in row:
            while (row_index, column) in occupied:
                column += 1
            if row_index + cell.row_span > len(rows):
                raise InvalidTableHtmlError(f"rowspan leaves the table at row {row_index + 1}")
            for dr in range(cell.row_span):
                for dc in range(cell.col_span):
                    position = (row_index + dr, column + dc)
                    if position in occupied:
                        raise InvalidTableHtmlError(f"Cells overlap at row {position[0] + 1}")
                    occupied.add(position)
            column += cell.col_span
        widths.append(max(c for r, c in occupied if r == row_index) + 1)
    if len(set(widths)) != 1:
        raise InvalidTableHtmlError(f"Rows have different widths: {widths}")
    width = widths[0]
    if len(occupied) != len(rows) * width:
        raise InvalidTableHtmlError("Table grid has holes")


def parse_table_html(reply: str) -> list[list[TableCell]]:
    """Parse the single HTML table contained in a model reply.

    Text outside the ``<table>`` element is ignored. Presentation tags inside cells
    are dropped and their text kept; ``<br>`` becomes a space.

    Args:
        reply: Model reply text.

    Returns:
        Table rows forming a rectangular grid.

    Raises:
        InvalidTableHtmlError: If the reply does not contain exactly one well-formed table.
    """
    parser = _TableParser()
    parser.feed(reply)
    parser.close()
    if parser.table_count != 1:
        raise InvalidTableHtmlError(f"Expected one <table>, found {parser.table_count}")
    _check_rectangular(parser.rows)
    return parser.rows
