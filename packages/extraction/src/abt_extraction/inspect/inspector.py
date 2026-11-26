"""Document-level PDF inspection."""

import hashlib
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pymupdf

from abt_contracts.ir.common import SourceInfo
from abt_contracts.ir.inspection import (
    INSPECTION_SCHEMA_VERSION,
    DocumentInfo,
    FontInfo,
    InspectionReport,
    InspectionSettings,
    InspectionSummary,
    PageInfo,
    ScriptStats,
)
from abt_extraction.errors import EmptyPdfError, EncryptedPdfError, InvalidPdfError
from abt_extraction.inspect.layout import ordered_pages, run_docling
from abt_extraction.inspect.page import inspect_page
from abt_extraction.inspect.settings import compile_script_patterns

_DISTRIBUTION_NAME = "abt-extraction"
_NOT_EMBEDDED_EXT = "n/a"


def open_pdf(pdf_path: Path) -> pymupdf.Document:
    """Open a PDF file and validate that it can be inspected.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        The opened document.

    Raises:
        InvalidPdfError: If the file cannot be opened or is not a PDF.
        EncryptedPdfError: If the PDF requires a password.
        EmptyPdfError: If the PDF has no pages.
    """
    try:
        doc = pymupdf.open(pdf_path)
    except (pymupdf.FileNotFoundError, pymupdf.FileDataError) as exc:
        raise InvalidPdfError(f"Cannot open {pdf_path}: {exc}") from exc
    if not doc.is_pdf:
        doc.close()
        raise InvalidPdfError(f"Not a PDF file: {pdf_path}")
    if doc.needs_pass:
        doc.close()
        raise EncryptedPdfError(f"PDF requires a password: {pdf_path}")
    if doc.page_count == 0:
        doc.close()
        raise EmptyPdfError(f"PDF has no pages: {pdf_path}")
    return doc


def source_info(pdf_path: Path) -> SourceInfo:
    """Hash and measure the source file.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        File name, SHA-256 digest and size.
    """
    with pdf_path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return SourceInfo(file_name=pdf_path.name, sha256=digest, size_bytes=pdf_path.stat().st_size)


def _collect_fonts(doc: pymupdf.Document) -> list[FontInfo]:
    """List fonts referenced by each page, merged by xref.

    Args:
        doc: The opened document.

    Returns:
        Fonts sorted by xref, each with the 1-based pages that use it.
    """
    fonts: dict[int, tuple[tuple, list[int]]] = {}
    for page_index in range(doc.page_count):
        for entry in doc.get_page_fonts(page_index):
            xref = entry[0]
            if xref not in fonts:
                fonts[xref] = (entry, [])
            fonts[xref][1].append(page_index + 1)
    return [
        FontInfo(
            xref=xref,
            ext=entry[1],
            font_type=entry[2],
            base_font=entry[3],
            encoding=entry[5],
            embedded=entry[1] != _NOT_EMBEDDED_EXT,
            pages=sorted(set(pages)),
        )
        for xref, (entry, pages) in sorted(fonts.items())
    ]


def _script_stats(pages: list[PageInfo], scripts: list[str]) -> ScriptStats:
    """Aggregate per-page script counts for the whole document.

    Args:
        pages: Inspected pages.
        scripts: Configured script names, in configuration order.

    Returns:
        Document totals and the dominant script.
    """
    totals: Counter[str] = Counter({name: 0 for name in scripts})
    for page in pages:
        totals.update(page.script_counts)
    dominant = max(scripts, key=lambda name: totals[name])
    return ScriptStats(
        char_counts=dict(totals), dominant=dominant if totals[dominant] > 0 else None
    )


def inspect_pdf(pdf_path: Path, settings: InspectionSettings) -> InspectionReport:
    """Inspect a PDF and build the full inspection report.

    Args:
        pdf_path: Path to the PDF file.
        settings: Inspection thresholds.

    Returns:
        The inspection report.

    Raises:
        InvalidPdfError: If the file cannot be opened, is not a PDF, has no readable
            metadata, or has a zero-area page.
        EncryptedPdfError: If the PDF requires a password.
        EmptyPdfError: If the PDF has no pages.
        InspectionConfigError: If ``settings.scripts`` contains an invalid script name.
        LayoutModelError: If the layout model files or device are unavailable.
        LayoutAnalysisError: If Docling layout analysis fails or its page count differs.
    """
    script_patterns = compile_script_patterns(settings.scripts)
    doc = open_pdf(pdf_path)
    try:
        metadata = doc.metadata
        if metadata is None:
            raise InvalidPdfError(f"PDF metadata is unavailable: {pdf_path}")
        toc = doc.get_toc()
        document = DocumentInfo(
            page_count=doc.page_count,
            metadata=dict[str, str | None](metadata),
            has_outline=bool(toc),
            outline_entry_count=len(toc),
            repaired=bool(doc.is_repaired),
        )
        rotations = [doc.load_page(index).rotation for index in range(doc.page_count)]
        fonts = _collect_fonts(doc)
    finally:
        doc.close()

    layout_pages = ordered_pages(
        run_docling(pdf_path, settings.layout, 1, document.page_count, page_image_scale=None)
    )
    pages = [
        inspect_page(layout_page, index + 1, rotations[index], settings, script_patterns)
        for index, layout_page in enumerate(layout_pages)
    ]

    return InspectionReport(
        schema_version=INSPECTION_SCHEMA_VERSION,
        inspector_version=version(_DISTRIBUTION_NAME),
        inspected_at=datetime.now(UTC),
        source=source_info(pdf_path),
        document=document,
        fonts=fonts,
        scripts=_script_stats(pages, settings.scripts),
        pages=pages,
        summary=InspectionSummary(
            scan_pages=[p.number for p in pages if p.flags.scan is not None],
            multi_column_pages=[p.number for p in pages if p.flags.multi_column],
            vertical_text_pages=[p.number for p in pages if p.flags.vertical_text],
        ),
        settings=settings,
    )
