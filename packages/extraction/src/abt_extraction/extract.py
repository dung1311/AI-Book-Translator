"""Whole-book extraction producing a BookDocument."""

import tempfile
from pathlib import Path

from abt_contracts.ir.book import BookDocument
from abt_contracts.ir.extraction import BatchExtraction, ExtractedBlock
from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.assemble import assemble
from abt_extraction.backends import create_extractor
from abt_extraction.backends.base import Extractor
from abt_extraction.furniture import mark_page_numbers, mark_toc_headings
from abt_extraction.inspect.inspector import open_pdf, source_info
from abt_extraction.merge import ParagraphMerger
from abt_extraction.ocr import add_text_layer, read_broken_blocks
from abt_extraction.structure import OutlineEntry, StructureDetector

_OCR_COPY_NAME = "ocr.pdf"
_BATCH_PREFIX = "pages-"
_PARTIAL_SUFFIX = ".partial"


def _batch_path(batch_dir: Path, first_page: int, last_page: int) -> Path:
    """Return the file holding the extracted blocks of a page range."""
    return batch_dir / f"{_BATCH_PREFIX}{first_page:05d}-{last_page:05d}.json"


def _read_batches(
    read_path: Path,
    page_count: int,
    settings: InspectionSettings,
    extractor: Extractor,
    batch_dir: Path | None,
) -> list[ExtractedBlock]:
    """Extract the pages in batches of ``settings.extract.batch_pages`` pages.

    Args:
        read_path: PDF to read, with OCR text layers when pages were scanned.
        page_count: Number of pages.
        settings: Settings providing the ``extract``, ``ocr`` and ``scan`` sections.
        extractor: Backend reading a page range.
        batch_dir: Directory where each batch is stored as JSON and reused when it
            exists, or ``None`` to keep batches in memory only.

    Returns:
        Blocks of every page in reading order.
    """
    size = settings.extract.batch_pages
    blocks: list[ExtractedBlock] = []
    for first in range(1, page_count + 1, size):
        last = min(first + size - 1, page_count)
        path = _batch_path(batch_dir, first, last) if batch_dir is not None else None
        if path is not None and path.exists():
            batch = BatchExtraction.model_validate_json(path.read_text(encoding="utf-8"))
        else:
            batch = extractor.extract_pages(read_path, first, last)
            batch = batch.model_copy(
                update={
                    "blocks": read_broken_blocks(
                        read_path, batch.blocks, settings.ocr, settings.scan
                    )
                }
            )
            if path is not None:
                partial = path.with_suffix(_PARTIAL_SUFFIX)
                partial.write_text(batch.model_dump_json(), encoding="utf-8")
                partial.replace(path)
        blocks.extend(batch.blocks)
    return blocks


def extract_book(
    pdf_path: Path, settings: InspectionSettings, batch_dir: Path | None = None
) -> BookDocument:
    """Extract a PDF in page batches, retype page numbers, join continued paragraphs,
    mark chapter and section headings and table of contents headings, and assemble
    the document.

    Scanned pages and pages with a broken text layer are read with OCR into an
    invisible text layer of a temporary copy, which is extracted instead of the
    original; blocks whose text is still broken are read with OCR region by region.

    Args:
        pdf_path: Path to the PDF file.
        settings: Settings providing the ``layout``, ``extract``, ``merge``, ``scan``,
            ``ocr``, ``structure`` and ``page_numbers`` sections.
        batch_dir: Existing directory where finished batches are stored and from which
            they are reused on a later call, or ``None`` to keep batches in memory.

    Returns:
        The assembled document.

    Raises:
        InvalidPdfError: If the file cannot be opened or is not a PDF.
        EncryptedPdfError: If the PDF requires a password.
        EmptyPdfError: If the PDF has no pages.
        InspectionConfigError: If the configured backend is unknown.
        LayoutModelError: If the layout model files or device are unavailable.
        OcrModelError: If a scanned page needs OCR and the OCR models are unavailable.
        LayoutAnalysisError: If layout analysis fails.
        AssemblyError: If the extracted batches do not cover every page.
    """
    doc = open_pdf(pdf_path)
    page_count = doc.page_count
    outline = [
        OutlineEntry(level=level, title=title, page=page)
        for level, title, page, *_ in doc.get_toc(simple=True)
        if page >= 1
    ]
    title = (doc.metadata or {}).get("title") or ""
    page_heights = [page.rect.height for page in doc]
    doc.close()

    extractor = create_extractor(settings)
    with tempfile.TemporaryDirectory() as work_dir:
        ocr_copy = Path(work_dir) / _OCR_COPY_NAME
        ocr_pages = add_text_layer(pdf_path, ocr_copy, settings.ocr, settings.scan)
        read_path = ocr_copy if ocr_pages else pdf_path
        extracted = _read_batches(read_path, page_count, settings, extractor, batch_dir)
    extracted = mark_page_numbers(extracted, page_heights, settings.page_numbers)
    blocks = ParagraphMerger(settings.merge).merge(extracted)
    blocks = StructureDetector(settings.structure).apply(blocks, outline, title)
    blocks = mark_toc_headings(blocks)
    merged = BatchExtraction(first_page=1, last_page=page_count, blocks=blocks)
    return assemble(source_info(pdf_path), page_count, [merged], extractor.name)
