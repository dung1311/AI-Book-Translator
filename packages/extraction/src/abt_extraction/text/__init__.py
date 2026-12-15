"""Styled text extraction from the PDF text layer."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from types import TracebackType

import pymupdf
import regex

from abt_contracts.ir.book import BlockType, Box, FootnoteRefMark
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import TextSettings
from abt_extraction.text.compose import ComposedText, compose, compose_code
from abt_extraction.text.hyphenation import Hyphenation
from abt_extraction.text.spans import Rect, Span, SpanKind, SpanReader, center, contains
from abt_extraction.writing_systems import right_to_left, separator

TEXT_BLOCK_TYPES = frozenset(
    {
        BlockType.HEADING,
        BlockType.PARAGRAPH,
        BlockType.LIST_ITEM,
        BlockType.CAPTION,
        BlockType.FOOTNOTE,
        BlockType.CODE,
        BlockType.PAGE_HEADER,
        BlockType.PAGE_FOOTER,
        BlockType.TOC,
    }
)
EXCLUDING_BLOCK_TYPES = frozenset({BlockType.TABLE, BlockType.FIGURE, BlockType.EQUATION})
_FOOTNOTE_PREFIX = "fn"

_BoxKey = tuple[int, int]
_BoxLines = tuple[int, list[list[Span]]]
_SAME_ROW_OVERLAP = 0.8
_INDENT_WINDOW = 3
_MAX_LINE_OVERLAP = 0.3


def _area(rect: Rect) -> float:
    """Return the area of a rectangle."""
    return (rect[2] - rect[0]) * (rect[3] - rect[1])


def _vertical_overlap(span: Rect, box: Rect) -> float:
    """Return the vertical overlap of a span and a box relative to the shorter height.

    Args:
        span: Span rectangle.
        box: Block box rectangle.

    Returns:
        Overlap height divided by the smaller of the two heights, or 0 when either
        height is zero.
    """
    overlap = min(span[3], box[3]) - max(span[1], box[1])
    shorter = min(span[3] - span[1], box[3] - box[1])
    if overlap <= 0 or shorter <= 0:
        return 0.0
    return overlap / shorter


def _line_rect(line: list[Span]) -> Rect:
    """Return the bounding rectangle of the spans of a line."""
    return (
        min(span.bbox[0] for span in line),
        min(span.bbox[1] for span in line),
        max(span.bbox[2] for span in line),
        max(span.bbox[3] for span in line),
    )


def _row_overlap(first: Rect, second: Rect) -> float:
    """Return the vertical overlap of two rectangles relative to the taller height.

    Args:
        first: First rectangle.
        second: Second rectangle.

    Returns:
        Overlap height divided by the larger height, or 0 when they do not overlap.
    """
    overlap = min(first[3], second[3]) - max(first[1], second[1])
    taller = max(first[3] - first[1], second[3] - second[1])
    return overlap / taller if overlap > 0 and taller > 0 else 0.0


def _visual_lines(lines: list[list[Span]]) -> list[list[Span]]:
    """Join text-layer lines that share a row.

    A line joins the first earlier row whose first line overlaps it vertically by at
    least ``_SAME_ROW_OVERLAP`` of the taller of the two heights; rows keep the text-layer order
    of their first line. The lines of a row are placed left to right, or
    right to left when their text is mostly in a right-to-left script, separated by
    ``writing_systems.separator`` when both adjoining spans are text spans and neither
    has whitespace there.

    Args:
        lines: Lines of spans in text-layer order.

    Returns:
        Rows, each holding the spans of its text-layer lines in row order.
    """
    rows: list[list[list[Span]]] = []
    for line in lines:
        rect = _line_rect(line)
        row = next(
            (row for row in rows if _row_overlap(rect, _line_rect(row[0])) >= _SAME_ROW_OVERLAP),
            None,
        )
        if row is None:
            rows.append([line])
        else:
            row.append(line)
    result: list[list[Span]] = []
    for row in rows:
        if len(row) > 1:
            rtl = right_to_left("".join(span.text for line in row for span in line))
            row.sort(key=lambda line: -_line_rect(line)[2] if rtl else _line_rect(line)[0])
        joined: list[Span] = list(row[0])
        for line in row[1:]:
            before, after = joined[-1].text, line[0].text
            texts = joined[-1].kind is SpanKind.TEXT and line[0].kind is SpanKind.TEXT
            gap = separator(before, after) if texts and before and after else ""
            if gap and not before[-1].isspace() and not after[0].isspace():
                line = [replace(line[0], text=gap + after), *line[1:]]
            joined.extend(line)
        result.append(joined)
    return result


def _split_footnote_label(composed: ComposedText) -> tuple[ComposedText, str | None]:
    """Move a leading footnote placeholder out of a footnote's text.

    Args:
        composed: Composed text of a footnote block.

    Returns:
        The text without the leading placeholder and its label, or the unchanged text
        and ``None`` when the text does not start with a footnote placeholder.
    """
    if not composed.text.startswith(f"<{_FOOTNOTE_PREFIX}"):
        return composed, None
    name = composed.text[1 : composed.text.index("/>")]
    mark = composed.marks.get(name)
    if not isinstance(mark, FootnoteRefMark):
        return composed, None
    marks = {key: value for key, value in composed.marks.items() if key != name}
    text = composed.text[len(f"<{name}/>") :].strip()
    return ComposedText(text=text, marks=marks), mark.label


class TextComposer:
    """Replace block text with styled text read from the PDF text layer."""

    def __init__(self, pdf_path: Path, settings: TextSettings) -> None:
        """Open the PDF and prepare the span reader.

        Args:
            pdf_path: Path to the PDF file.
            settings: Styled text extraction settings.
        """
        self._doc = pymupdf.open(pdf_path)
        self._reader = SpanReader(settings)
        self._min_overlap = settings.min_vertical_overlap
        self._indent = (settings.min_paragraph_indent_pt, settings.max_paragraph_indent_pt)
        self._min_short_gap = settings.min_short_line_gap_pt
        self._paragraph_end = regex.compile(settings.paragraph_end_pattern)

    def __enter__(self) -> "TextComposer":
        """Return the composer for use in a ``with`` block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the PDF."""
        self._doc.close()

    def _assign(self, blocks: list[ExtractedBlock]) -> dict[_BoxKey, list[Span]]:
        """Assign every span of the blocks' pages to at most one text block box.

        A span whose centre lies in a table, figure or equation box is dropped. Other
        spans go to the text block box whose horizontal range contains the span centre
        and whose vertical overlap with the span, relative to the shorter of the two
        heights, is largest and at least ``min_vertical_overlap``; ties go to the
        smallest box.

        Args:
            blocks: Blocks of a batch.

        Returns:
            Spans in PyMuPDF order per ``(block index, box index)``.
        """
        text_boxes: dict[int, list[tuple[_BoxKey, Rect]]] = defaultdict(list)
        excluding: dict[int, list[Rect]] = defaultdict(list)
        for block_index, block in enumerate(blocks):
            for box_index, box in enumerate(block.layout.boxes):
                if block.type in TEXT_BLOCK_TYPES:
                    text_boxes[box.page].append(((block_index, box_index), box.bbox))
                elif block.type in EXCLUDING_BLOCK_TYPES:
                    excluding[box.page].append(box.bbox)

        assigned: dict[_BoxKey, list[Span]] = defaultdict(list)
        min_overlap = self._min_overlap
        for page_number, candidates in text_boxes.items():
            page = self._doc.load_page(page_number - 1)
            for span in self._reader.read_page(page, self._doc):
                point = center(span.bbox)
                if any(contains(rect, point) for rect in excluding[page_number]):
                    continue
                scored = [
                    (_vertical_overlap(span.bbox, rect), -_area(rect), key)
                    for key, rect in candidates
                    if rect[0] <= point[0] <= rect[2]
                ]
                best = max(scored, default=None)
                if best is not None and best[0] >= min_overlap:
                    assigned[best[2]].append(span)
        return assigned

    def _paragraph_starts(self, boxes: list[_BoxLines]) -> set[tuple[int, int]]:
        """Find lines of a paragraph block that start a new paragraph.

        Boxes where fewer than half of the lines start within ``min_paragraph_indent_pt``
        of the leftmost line, such as centred text, are not split. In other boxes, a
        line other than the first starts a paragraph when it overlaps the line before it
        vertically by at most ``_MAX_LINE_OVERLAP`` of the shorter height, is indented
        by ``min_paragraph_indent_pt`` to ``max_paragraph_indent_pt`` from the leftmost
        line among the ``_INDENT_WINDOW`` lines before and after it, and the line before
        it ends at least ``min_short_line_gap_pt`` before the box's rightmost line end or
        matches ``paragraph_end_pattern``.

        Args:
            boxes: Lines of spans per box of the block.

        Returns:
            ``(box index, line index)`` of every such line.
        """
        low, high = self._indent
        starts: set[tuple[int, int]] = set()
        for box_index, (_page, lines) in enumerate(boxes):
            rects = [_line_rect(line) for line in lines]
            if len(rects) < 2:
                continue
            right = max(rect[2] for rect in rects)
            left = min(rect[0] for rect in rects)
            flush = sum(1 for rect in rects if rect[0] - left < low)
            if 2 * flush < len(rects):
                continue
            for index in range(1, len(lines)):
                if _vertical_overlap(rects[index], rects[index - 1]) > _MAX_LINE_OVERLAP:
                    continue
                window = rects[max(0, index - _INDENT_WINDOW) : index + _INDENT_WINDOW + 1]
                if not low <= rects[index][0] - min(rect[0] for rect in window) <= high:
                    continue
                previous = "".join(span.text for span in lines[index - 1]).rstrip()
                if (
                    right - rects[index - 1][2] >= self._min_short_gap
                    or self._paragraph_end.search(previous) is not None
                ):
                    starts.add((box_index, index))
        return starts

    def _split_paragraph(
        self, block: ExtractedBlock, boxes: list[_BoxLines]
    ) -> list[tuple[ExtractedBlock, list[_BoxLines]]]:
        """Split a paragraph block before the lines that start a new paragraph.

        Args:
            block: Paragraph block.
            boxes: Lines of spans per box of the block, in box order.

        Returns:
            One ``(block, boxes)`` pair per paragraph; a part's layout boxes are the
            original boxes it covers whole, or their parts spanning its lines.
        """
        starts = self._paragraph_starts(boxes)
        if not starts:
            return [(block, boxes)]
        parts: list[list[tuple[int, list[list[Span]]]]] = [[]]
        for box_index, (_page, lines) in enumerate(boxes):
            for line_index, line in enumerate(lines):
                if (box_index, line_index) in starts:
                    parts.append([])
                part = parts[-1]
                if not part or part[-1][0] != box_index:
                    part.append((box_index, []))
                part[-1][1].append(line)
        result: list[tuple[ExtractedBlock, list[_BoxLines]]] = []
        for part in parts:
            layout_boxes: list[Box] = []
            part_boxes: list[_BoxLines] = []
            for box_index, lines in part:
                original = block.layout.boxes[box_index]
                if len(lines) == len(boxes[box_index][1]):
                    layout_boxes.append(original)
                else:
                    rects = [_line_rect(line) for line in lines]
                    bbox = (
                        original.bbox[0],
                        min(rect[1] for rect in rects),
                        original.bbox[2],
                        max(rect[3] for rect in rects),
                    )
                    layout_boxes.append(Box(page=original.page, bbox=bbox))
                part_boxes.append((original.page, lines))
            layout = block.layout.model_copy(update={"boxes": layout_boxes})
            result.append((block.model_copy(update={"layout": layout}), part_boxes))
        return result

    def _mark_leading_label(
        self, boxes: list[tuple[int, list[list[Span]]]]
    ) -> list[tuple[int, list[list[Span]]]]:
        """Turn the first span of a footnote into a footnote marker when it is a label.

        Args:
            boxes: Lines of spans per box of a footnote block.

        Returns:
            The boxes with the first span reclassified as a footnote marker when it is a
            text span matching the footnote marker pattern.
        """
        if not boxes or not boxes[0][1] or not boxes[0][1][0]:
            return boxes
        page, lines = boxes[0]
        first = lines[0][0]
        if first.kind is not SpanKind.TEXT or not self._reader.is_footnote_marker(first.text):
            return boxes
        marker = replace(
            first, kind=SpanKind.FOOTNOTE, italic=False, bold=False, code=False, link=None
        )
        return [(page, [[marker, *lines[0][1:]], *lines[1:]]), *boxes[1:]]

    def apply(self, blocks: list[ExtractedBlock]) -> list[ExtractedBlock]:
        """Replace the text of text blocks with composed styled text.

        Args:
            blocks: Blocks of a batch in reading order.

        Returns:
            Blocks where text blocks carry composed text, marks and, for footnotes,
            ``footnote_label``; paragraph blocks are split where a new paragraph starts
            (see ``_paragraph_starts``); text blocks without text whose boxes all have
            zero width or height are dropped; other blocks are returned unchanged.
        """
        assigned = self._assign(blocks)
        hyphenation = Hyphenation(span.text for spans in assigned.values() for span in spans)
        result: list[ExtractedBlock] = []
        for block_index, block in enumerate(blocks):
            if block.type not in TEXT_BLOCK_TYPES:
                result.append(block)
                continue
            boxes: list[_BoxLines] = []
            for box_index, box in enumerate(block.layout.boxes):
                lines: dict[tuple[int, int], list[Span]] = {}
                for span in assigned.get((block_index, box_index), []):
                    lines.setdefault(span.line, []).append(span)
                boxes.append((box.page, _visual_lines(list(lines.values()))))
            if block.type == BlockType.FOOTNOTE:
                boxes = self._mark_leading_label(boxes)
            parts = (
                self._split_paragraph(block, boxes)
                if block.type == BlockType.PARAGRAPH
                else [(block, boxes)]
            )
            for part, part_boxes in parts:
                composed = (
                    compose_code(part_boxes)
                    if part.type == BlockType.CODE
                    else compose(part_boxes, hyphenation)
                )
                if not composed.text.strip() and all(
                    box.bbox[0] >= box.bbox[2] or box.bbox[1] >= box.bbox[3]
                    for box in part.layout.boxes
                ):
                    continue
                label = None
                if part.type == BlockType.FOOTNOTE:
                    composed, label = _split_footnote_label(composed)
                result.append(
                    part.model_copy(
                        update={
                            "text": composed.text,
                            "marks": composed.marks,
                            "footnote_label": label,
                        }
                    )
                )
        return result


__all__ = ["TextComposer"]
