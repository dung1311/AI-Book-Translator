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
from abt_rendering.html import block_marker
from abt_rendering.render import RenderOutputs, render

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_SKIPPED_TYPES = frozenset({BlockType.PAGE_HEADER, BlockType.PAGE_FOOTER, BlockType.LIST})
_FC_MATCH = "fc-match"
_FC_FORMAT = "%{family}\n%{file}"
_FC_TIMEOUT_S = 10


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
        expected_blocks: Blocks of the render IR that must appear in the output.
        rendered_blocks: Blocks found in the generated HTML.
        failed_blocks: Blocks shown untranslated.
        review_blocks: Blocks flagged for review.
        page_count: Pages of the output PDF.
    """

    missing_glyphs: list[str]
    blank_pages: list[int]
    expected_blocks: int
    rendered_blocks: int
    failed_blocks: int
    review_blocks: int
    page_count: int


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
            InvalidRequestError: If a choice is not offered.
        """
        profile = self._choices.profiles.get(options.profile)
        paper = self._choices.paper_sizes.get(options.paper)
        if profile is None or paper is None or options.body_font not in self._choices.body_fonts:
            raise InvalidRequestError("Unknown layout profile, paper size or font")
        if options.font_size_pt is not None and options.font_size_pt <= 0:
            raise InvalidRequestError("Font size must be positive")
        page = self._base.page.model_copy(
            update={"size": paper.css, "margin": options.margin or profile.margin}
        )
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
            page_count = pdf.page_count
        statuses = [block.translation for block in document.blocks]
        return outputs, QaReport(
            missing_glyphs=missing,
            blank_pages=blank,
            expected_blocks=len(expected),
            rendered_blocks=rendered,
            failed_blocks=sum(t.status == TranslationStatus.FAILED for t in statuses),
            review_blocks=sum(
                t.status == TranslationStatus.TRANSLATED and bool(t.review) for t in statuses
            ),
            page_count=page_count,
        )
