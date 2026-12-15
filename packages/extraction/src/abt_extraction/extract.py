"""Whole-book extraction producing a BookDocument."""

import tempfile
from pathlib import Path

from abt_contracts.ir.book import BookDocument
from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.assemble import assemble
from abt_extraction.backends import create_extractor
from abt_extraction.furniture import mark_page_numbers
from abt_extraction.inspect.inspector import open_pdf, source_info
from abt_extraction.merge import ParagraphMerger
from abt_extraction.ocr import add_text_layer, read_broken_blocks
from abt_extraction.structure import OutlineEntry, StructureDetector

_OCR_COPY_NAME = "ocr.pdf"


def extract_book(pdf_path: Path, settings: InspectionSettings) -> BookDocument:
    """Extract every page of a PDF in a single batch, retype page numbers, join
    continued paragraphs, mark chapter and section headings and assemble the document.

    Scanned pages and pages with a broken text layer are read with OCR into an
    invisible text layer of a temporary copy, which is extracted instead of the
    original; blocks whose text is still broken are read with OCR region by region.

    Args:
        pdf_path: Path to the PDF file.
        settings: Settings providing the ``layout``, ``extract``, ``merge``, ``scan``,
            ``ocr``, ``structure`` and ``page_numbers`` sections.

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
        batch = extractor.extract_pages(read_path, 1, page_count)
        extracted = read_broken_blocks(read_path, batch.blocks, settings.ocr, settings.scan)
    extracted = mark_page_numbers(extracted, page_heights, settings.page_numbers)
    blocks = ParagraphMerger(settings.merge).merge(extracted)
    blocks = StructureDetector(settings.structure).apply(blocks, outline, title)
    merged = batch.model_copy(update={"blocks": blocks})
    return assemble(source_info(pdf_path), page_count, [merged], extractor.name)
