"""Reading and classifying text-layer spans of a PDF page with PyMuPDF."""

from dataclasses import dataclass
from enum import Enum

import pymupdf
import regex

from abt_contracts.ir.inspection import TextSettings
from abt_extraction.writing_systems import (
    normalize_hyphens,
    normalize_ideographs,
    normalize_presentation_forms,
)

Rect = tuple[float, float, float, float]

_SUBSET_PREFIX = regex.compile(r"^[A-Z]{6}\+")
_SUPERSCRIPT_FLAG = 1
_ITALIC_FLAG = 2
_BOLD_FLAG = 16
_MONOSPACE_FLAG = 8
_TEXT_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_LIGATURES


class SpanKind(Enum):
    """Role of a span in the composed text."""

    TEXT = "text"
    MATH = "math"
    FOOTNOTE = "footnote"


@dataclass(frozen=True)
class LinkTarget:
    """Destination of a link; links with equal targets are interchangeable.

    Attributes:
        href: Target URI of an external link.
        page: 1-based target page of an internal link.
        point: Target point in displayed coordinates of the target page.
    """

    href: str | None
    page: int | None
    point: tuple[float, float] | None


@dataclass(frozen=True)
class Link:
    """Link area on a page with its target.

    Attributes:
        rect: Clickable area in displayed page coordinates.
        target: Link destination.
    """

    rect: Rect
    target: LinkTarget


@dataclass(frozen=True)
class Span:
    """Classified text-layer span.

    Attributes:
        text: Span text.
        bbox: Span box in displayed page coordinates.
        line: Identifier of the PyMuPDF line holding the span, unique per page.
        kind: Role of the span.
        italic: Whether a text span is italic.
        bold: Whether a text span is bold.
        code: Whether a text span is in a monospace font.
        link: Target of the link covering the span centre, for text spans.
    """

    text: str
    bbox: Rect
    line: tuple[int, int]
    kind: SpanKind
    italic: bool
    bold: bool
    code: bool
    link: LinkTarget | None


@dataclass(frozen=True)
class _RawSpan:
    """Span as read from PyMuPDF before classification."""

    text: str
    bbox: Rect
    line: tuple[int, int]
    font: str
    flags: int


class SpanReader:
    """Read and classify the spans of PDF pages according to text settings."""

    def __init__(self, settings: TextSettings) -> None:
        """Compile the configured patterns.

        Args:
            settings: Styled text extraction settings.
        """
        self._settings = settings
        self._math_fonts = [regex.compile(pattern) for pattern in settings.math_fonts]
        self._ambiguous_fonts = [regex.compile(pattern) for pattern in settings.ambiguous_fonts]
        self._code_fonts = [regex.compile(pattern) for pattern in settings.code_fonts]
        self._footnote_marker = regex.compile(settings.footnote_marker_pattern)

    @staticmethod
    def _displayed(rect: pymupdf.Rect, page: pymupdf.Page) -> Rect:
        """Convert an unrotated page rectangle to displayed coordinates.

        Args:
            rect: Rectangle in unrotated page coordinates.
            page: Page owning the rectangle.

        Returns:
            ``(x0, y0, x1, y1)`` in displayed page coordinates.
        """
        shown = (rect * page.rotation_matrix).normalize()
        return (shown.x0, shown.y0, shown.x1, shown.y1)

    def _links(self, page: pymupdf.Page, doc: pymupdf.Document) -> list[Link]:
        """Collect the external and internal links of a page.

        Args:
            page: PDF page.
            doc: Document owning the page.

        Returns:
            Links with a URI, or with a resolvable target page and point; other links
            are skipped.
        """
        links: list[Link] = []
        for raw in page.get_links():
            rect = self._displayed(pymupdf.Rect(raw["from"]), page)
            if raw["kind"] == pymupdf.LINK_URI and raw.get("uri"):
                target = LinkTarget(href=raw["uri"], page=None, point=None)
                links.append(Link(rect=rect, target=target))
                continue
            target_index = raw.get("page", -1)
            target = raw.get("to")
            if raw["kind"] not in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) or target is None:
                continue
            if not 0 <= target_index < doc.page_count:
                continue
            target_page = doc.load_page(target_index)
            shown = pymupdf.Point(target) * target_page.rotation_matrix
            internal = LinkTarget(href=None, page=target_index + 1, point=(shown.x, shown.y))
            links.append(Link(rect=rect, target=internal))
        return links

    def _raw_spans(self, page: pymupdf.Page) -> list[_RawSpan]:
        """Read non-empty spans of a page in PyMuPDF order.

        Args:
            page: PDF page.

        Ligatures are expanded into their component letters.

        Returns:
            Spans with font names stripped of subset prefixes.

        Raises:
            TypeError: If PyMuPDF does not return a dictionary.
        """
        data = page.get_text("dict", flags=_TEXT_FLAGS)
        if not isinstance(data, dict):
            raise TypeError(f"Unexpected PyMuPDF text dict of type {type(data).__name__}")
        spans: list[_RawSpan] = []
        for block_index, block in enumerate(data["blocks"]):
            for line_index, line in enumerate(block.get("lines", [])):
                for span in line["spans"]:
                    if not span["text"]:
                        continue
                    spans.append(
                        _RawSpan(
                            text=normalize_hyphens(
                                normalize_presentation_forms(normalize_ideographs(span["text"]))
                            ),
                            bbox=self._displayed(pymupdf.Rect(span["bbox"]), page),
                            line=(block_index, line_index),
                            font=_SUBSET_PREFIX.sub("", span["font"]),
                            flags=span["flags"],
                        )
                    )
        return spans

    def _math_flags(self, spans: list[_RawSpan]) -> list[bool]:
        """Decide which spans are mathematics.

        Spans in math-only fonts are mathematics; spans in ambiguous fonts become
        mathematics when adjacent on the same line to a mathematics span, propagating
        across runs of ambiguous spans.

        Args:
            spans: Spans in PyMuPDF order.

        Returns:
            One flag per span.
        """
        is_math = [any(p.search(s.font) for p in self._math_fonts) for s in spans]
        ambiguous = [any(p.search(s.font) for p in self._ambiguous_fonts) for s in spans]
        gap = self._settings.math_join_gap_pt
        changed = True
        while changed:
            changed = False
            for index, span in enumerate(spans):
                if is_math[index] or not ambiguous[index]:
                    continue
                for other in (index - 1, index + 1):
                    if not 0 <= other < len(spans) or not is_math[other]:
                        continue
                    neighbour = spans[other]
                    if neighbour.line != span.line:
                        continue
                    left, right = (neighbour, span) if other < index else (span, neighbour)
                    if right.bbox[0] - left.bbox[2] <= gap:
                        is_math[index] = True
                        changed = True
                        break
        return is_math

    def _is_code(self, span: _RawSpan) -> bool:
        """Return whether a span is set in a monospace font."""
        return bool(span.flags & _MONOSPACE_FLAG) or any(
            pattern.search(span.font) for pattern in self._code_fonts
        )

    def is_footnote_marker(self, text: str) -> bool:
        """Return whether a text matches the configured footnote marker pattern.

        Args:
            text: Span text.

        Returns:
            True when the stripped text matches ``footnote_marker_pattern``.
        """
        return bool(self._footnote_marker.match(text.strip()))

    def read_page(self, page: pymupdf.Page, doc: pymupdf.Document) -> list[Span]:
        """Read and classify every span of a page.

        Args:
            page: PDF page.
            doc: Document owning the page.

        Returns:
            Classified spans in PyMuPDF order.
        """
        raw_spans = self._raw_spans(page)
        links = self._links(page, doc)
        math = self._math_flags(raw_spans)
        spans: list[Span] = []
        for raw, is_math in zip(raw_spans, math, strict=True):
            if is_math:
                kind = SpanKind.MATH
            elif raw.flags & _SUPERSCRIPT_FLAG and self.is_footnote_marker(raw.text):
                kind = SpanKind.FOOTNOTE
            else:
                kind = SpanKind.TEXT
            text_span = kind is SpanKind.TEXT
            spans.append(
                Span(
                    text=raw.text,
                    bbox=raw.bbox,
                    line=raw.line,
                    kind=kind,
                    italic=text_span and bool(raw.flags & _ITALIC_FLAG),
                    bold=text_span and bool(raw.flags & _BOLD_FLAG),
                    code=text_span and self._is_code(raw),
                    link=_link_at(raw.bbox, links) if text_span else None,
                )
            )
        return spans


def center(rect: Rect) -> tuple[float, float]:
    """Return the centre of a rectangle.

    Args:
        rect: ``(x0, y0, x1, y1)``.

    Returns:
        ``(x, y)`` centre.
    """
    return ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)


def contains(rect: Rect, point: tuple[float, float]) -> bool:
    """Return whether a point lies inside a rectangle, edges included.

    Args:
        rect: ``(x0, y0, x1, y1)``.
        point: ``(x, y)``.

    Returns:
        True when the point is inside the rectangle.
    """
    return rect[0] <= point[0] <= rect[2] and rect[1] <= point[1] <= rect[3]


def _link_at(bbox: Rect, links: list[Link]) -> LinkTarget | None:
    """Return the target of the first link whose area contains the centre of a box.

    Args:
        bbox: Span box.
        links: Links of the page.

    Returns:
        The covering link's target, or ``None``.
    """
    point = center(bbox)
    return next((link.target for link in links if contains(link.rect, point)), None)
