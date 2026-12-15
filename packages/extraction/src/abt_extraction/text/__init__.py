"""Styled text extraction from the PDF text layer."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from types import TracebackType

import pymupdf

from abt_contracts.ir.book import BlockType, FootnoteRefMark
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import TextSettings
from abt_extraction.text.compose import ComposedText, compose
from abt_extraction.text.spans import Rect, Span, SpanKind, SpanReader, center, contains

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
    }
)
EXCLUDING_BLOCK_TYPES = frozenset({BlockType.TABLE, BlockType.FIGURE, BlockType.EQUATION})
_FOOTNOTE_PREFIX = "fn"

_BoxKey = tuple[int, int]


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
        marker = replace(first, kind=SpanKind.FOOTNOTE, italic=False, bold=False, link=None)
        return [(page, [[marker, *lines[0][1:]], *lines[1:]]), *boxes[1:]]

    def apply(self, blocks: list[ExtractedBlock]) -> list[ExtractedBlock]:
        """Replace the text of text blocks with composed styled text.

        Args:
            blocks: Blocks of a batch in reading order.

        Returns:
            Blocks where text blocks carry composed text, marks and, for footnotes,
            ``footnote_label``; text blocks without text whose boxes all have zero
            width or height are dropped; other blocks are returned unchanged.
        """
        assigned = self._assign(blocks)
        result: list[ExtractedBlock] = []
        for block_index, block in enumerate(blocks):
            if block.type not in TEXT_BLOCK_TYPES:
                result.append(block)
                continue
            boxes: list[tuple[int, list[list[Span]]]] = []
            for box_index, box in enumerate(block.layout.boxes):
                lines: dict[tuple[int, int], list[Span]] = {}
                for span in assigned.get((block_index, box_index), []):
                    lines.setdefault(span.line, []).append(span)
                boxes.append((box.page, list(lines.values())))
            if block.type == BlockType.FOOTNOTE:
                boxes = self._mark_leading_label(boxes)
            composed = compose(boxes)
            if not composed.text.strip() and all(
                box.bbox[0] >= box.bbox[2] or box.bbox[1] >= box.bbox[3]
                for box in block.layout.boxes
            ):
                continue
            label = None
            if block.type == BlockType.FOOTNOTE:
                composed, label = _split_footnote_label(composed)
            result.append(
                block.model_copy(
                    update={"text": composed.text, "marks": composed.marks, "footnote_label": label}
                )
            )
        return result


__all__ = ["TextComposer"]
