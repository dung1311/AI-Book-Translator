"""Rendering of translated books with layout options and quality checks."""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf
import regex
from fontTools.ttLib import TTFont

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.rendering import RenderSettings
from abt_contracts.ir.translation import RenderDocument, TranslationStatus
from abt_library.errors import InvalidRequestError
from abt_library.settings import ExportSettings
from abt_rendering.html import block_marker, heading_anchor
from abt_rendering.render import RenderOutputs, render

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_SKIPPED_TYPES = frozenset(
    {BlockType.PAGE_HEADER, BlockType.PAGE_FOOTER, BlockType.LIST, BlockType.TOC}
)
_HEADING_TYPES = frozenset({BlockType.CHAPTER, BlockType.SECTION, BlockType.HEADING})
_FC_MATCH = "fc-match"
_FC_FORMAT = "%{family}\n%{file}"
_FC_TIMEOUT_S = 10
_LENGTH = regex.compile(r"^(\d+(?:\.\d+)?)(mm|cm|in|pt|px)$")
_POINTS_PER_UNIT = {"mm": 72 / 25.4, "cm": 72 / 2.54, "in": 72.0, "pt": 1.0, "px": 0.75}
_OVERFLOW_TOLERANCE_PT = 1.0


@dataclass(frozen=True)
class ExportOptions:
    """Layout chosen in the Export PDF dialog.

    Attributes:
        profile: Layout profile key.
        paper: Paper size key.
        body_font: Body font family.
        font_size_pt: Body font size, or ``None`` for the profile size.
        margin: CSS page margin, or ``None`` for the profile margin.
    """

    profile: str
    paper: str
    body_font: str
    font_size_pt: float | None
    margin: str | None


@dataclass(frozen=True)
class QaReport:
    """Quality checks of a rendered book.

    Attributes:
        missing_glyphs: Characters of the translation absent from the body font.
        blank_pages: 1-based numbers of output pages without text or images.
        overflow_pages: 1-based numbers of output pages with text, images or lines
            beyond the left or right page margin.
        stranded_heading_pages: 1-based numbers of output pages ending with a
            heading that has too little room for body text after it.
        expected_blocks: Blocks of the render IR that must appear in the output.
        rendered_blocks: Blocks found in the generated HTML.
        failed_blocks: Blocks shown untranslated.
        review_blocks: Blocks flagged for review.
        page_count: Pages of the output PDF.
    """

    missing_glyphs: list[str]
    blank_pages: list[int]
    overflow_pages: list[int]
    stranded_heading_pages: list[int]
    expected_blocks: int
    rendered_blocks: int
    failed_blocks: int
    review_blocks: int
    page_count: int


def page_margins(margin: str) -> tuple[float, float, float, float]:
    """Return the widths of a CSS ``margin`` shorthand in points.

    Args:
        margin: One to four lengths in ``mm``, ``cm``, ``in``, ``pt`` or ``px``.

    Returns:
        Top, right, bottom and left margins in points.

    Raises:
        InvalidRequestError: If the value is not one to four such lengths.
    """
    values: list[float] = []
    for part in margin.split():
        match = _LENGTH.match(part)
        if match is None:
            raise InvalidRequestError(f"Invalid page margin: {margin}")
        values.append(float(match.group(1)) * _POINTS_PER_UNIT[match.group(2)])
    if not 1 <= len(values) <= 4:
        raise InvalidRequestError(f"Invalid page margin: {margin}")
    top = values[0]
    right = values[1] if len(values) > 1 else top
    bottom = values[2] if len(values) > 2 else top
    left = values[3] if len(values) == 4 else right
    return top, right, bottom, left


def _overflows(page: pymupdf.Page, left: float, right: float) -> bool:
    """Return whether a page has content beyond its side margins.

    Args:
        page: Output PDF page.
        left: Left margin in points.
        right: Right margin in points.

    Returns:
        True when a text block, image or drawing crosses a side margin.
    """
    low = left - _OVERFLOW_TOLERANCE_PT
    high = page.rect.width - right + _OVERFLOW_TOLERANCE_PT
    boxes = [pymupdf.Rect(block[:4]) for block in page.get_text("blocks")]
    boxes += [pymupdf.Rect(info["bbox"]) for info in page.get_image_info()]
    boxes += [drawing["rect"] for drawing in page.get_drawings()]
    return any(box.x0 < low or box.x1 > high for box in boxes)


def _stranded_headings(
    pdf: pymupdf.Document, document: RenderDocument, bottom: float, room: float
) -> list[int]:
    """Return the pages whose headings sit too close to the bottom margin.

    Heading positions come from the named destinations of the rendered heading ids.

    Args:
        pdf: Rendered book PDF.
        document: Render document of the book.
        bottom: Bottom page margin in points.
        room: Minimum space in points between a heading's top and the bottom margin.

    Returns:
        Sorted 1-based page numbers.
    """
    anchors = {
        heading_anchor(block.id) for block in document.blocks if block.type in _HEADING_TYPES
    }
    pages: set[int] = set()
    for name, target in pdf.resolve_names().items():
        if name not in anchors:
            continue
        page = pdf[target["page"]]
        heading_top = page.rect.height - target["to"][1]
        if page.rect.height - bottom - heading_top < room:
            pages.add(target["page"] + 1)
    return sorted(pages)


def _font_file(family: str) -> str:
    """Return the font file fontconfig selects for a family.

    Raises:
        InvalidRequestError: If fontconfig fails or substitutes another family.
    """
    try:
        result = subprocess.run(
            [_FC_MATCH, "-f", _FC_FORMAT, family],
            capture_output=True,
            text=True,
            check=True,
            timeout=_FC_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise InvalidRequestError(f"Cannot locate font {family}: {exc}") from exc
    names, _, path = result.stdout.partition("\n")
    if family not in [name.strip() for name in names.split(",")]:
        raise InvalidRequestError(f"Font {family} is not installed")
    return path.strip()


def _translated_text(document: RenderDocument) -> str:
    """Return all translated text of a render IR without placeholder tags."""
    parts: list[str] = []
    for block in document.blocks:
        translation = block.translation
        if translation.status != TranslationStatus.TRANSLATED:
            continue
        if translation.text is not None:
            parts.append(_TAG.sub("", translation.text))
        for row in translation.cells or []:
            parts.extend(_TAG.sub("", cell) for cell in row)
    return "".join(parts)


class ExportService:
    """Render books with export options and check the result."""

    def __init__(self, base: RenderSettings, choices: ExportSettings) -> None:
        """Create the service.

        Args:
            base: Settings loaded from ``render.yaml``.
            choices: Layout choices of the Export PDF dialog.
        """
        self._base = base
        self._choices = choices

    def default_options(self) -> ExportOptions:
        """Return the preselected export options."""
        return ExportOptions(
            profile=self._choices.default_profile,
            paper=self._choices.default_paper,
            body_font=self._choices.body_fonts[0],
            font_size_pt=None,
            margin=None,
        )

    def settings(self, options: ExportOptions) -> RenderSettings:
        """Build render settings from export options.

        Raises:
            InvalidRequestError: If a choice is not offered, the font size is not
                positive or the margin is not one to four CSS lengths.
        """
        profile = self._choices.profiles.get(options.profile)
        paper = self._choices.paper_sizes.get(options.paper)
        if profile is None or paper is None or options.body_font not in self._choices.body_fonts:
            raise InvalidRequestError("Unknown layout profile, paper size or font")
        if options.font_size_pt is not None and options.font_size_pt <= 0:
            raise InvalidRequestError("Font size must be positive")
        margin = options.margin or profile.margin
        page_margins(margin)
        page = self._base.page.model_copy(update={"size": paper.css, "margin": margin})
        text = self._base.text.model_copy(
            update={
                "font_size_pt": options.font_size_pt or profile.font_size_pt,
                "line_height": profile.line_height,
            }
        )
        fonts = self._base.fonts.model_copy(update={"body": [options.body_font]})
        return self._base.model_copy(update={"page": page, "text": text, "fonts": fonts})

    def options(self, values: dict[str, Any]) -> ExportOptions:
        """Build export options from stored values.

        Raises:
            InvalidRequestError: If a value has the wrong type.
        """
        try:
            return ExportOptions(**values)
        except TypeError as exc:
            raise InvalidRequestError(f"Invalid export options: {exc}") from exc

    def export(
        self, document: RenderDocument, source_pdf: Path, out_dir: Path, options: ExportOptions
    ) -> tuple[RenderOutputs, QaReport]:
        """Render a book into a directory and check the output.

        Args:
            document: Render document with the current translations.
            source_pdf: Source PDF used for image crops.
            out_dir: Output directory.
            options: Layout options.

        Returns:
            Paths of the rendered files and their quality report.

        Raises:
            InvalidRequestError: If an option is invalid or the body font is missing.
            RenderError: If rendering fails.
        """
        settings = self.settings(options)
        outputs = render(document, source_pdf, settings, out_dir)
        cmap = TTFont(_font_file(options.body_font), fontNumber=0).getBestCmap() or {}
        missing = sorted(
            {char for char in _translated_text(document) if not char.isspace()}
            - {chr(code) for code in cmap}
        )
        html = outputs.book_html.read_text(encoding="utf-8")
        expected = [block for block in document.blocks if block.type not in _SKIPPED_TYPES]
        rendered = sum(block_marker(block.id) in html for block in expected)
        with pymupdf.open(outputs.book_pdf) as pdf:
            blank = [
                index + 1
                for index in range(pdf.page_count)
                if not str(pdf[index].get_text("text")).strip() and not pdf[index].get_images()
            ]
            _top, right, bottom, left = page_margins(settings.page.margin)
            overflow = [
                index + 1 for index in range(pdf.page_count) if _overflows(pdf[index], left, right)
            ]
            line = settings.text.font_size_pt * settings.text.line_height
            stranded = _stranded_headings(
                pdf, document, bottom, line * self._choices.min_lines_after_heading
            )
            page_count = pdf.page_count
        statuses = [block.translation for block in document.blocks]
        return outputs, QaReport(
            missing_glyphs=missing,
            blank_pages=blank,
            overflow_pages=overflow,
            stranded_heading_pages=stranded,
            expected_blocks=len(expected),
            rendered_blocks=rendered,
            failed_blocks=sum(t.status == TranslationStatus.FAILED for t in statuses),
            review_blocks=sum(
                t.status == TranslationStatus.TRANSLATED and bool(t.review) for t in statuses
            ),
            page_count=page_count,
        )
