"""Whole-book extraction producing a BookDocument."""

import tempfile
from pathlib import Path

from abt_contracts.ir.book import BookDocument
from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.assemble import assemble
from abt_extraction.backends import create_extractor
from abt_extraction.inspect.inspector import open_pdf, source_info
from abt_extraction.merge import ParagraphMerger
from abt_extraction.ocr import add_text_layer
from abt_extraction.structure import OutlineEntry, StructureDetector

_OCR_COPY_NAME = "ocr.pdf"


def extract_book(pdf_path: Path, settings: InspectionSettings) -> BookDocument:
    """Extract every page of a PDF in a single batch, join continued paragraphs, mark
    chapter and section headings and assemble the document.

    Scanned pages are read with OCR into an invisible text layer of a temporary copy,
    which is extracted instead of the original.

    Args:
        pdf_path: Path to the PDF file.
        settings: Settings providing the ``layout``, ``extract``, ``merge``, ``scan``,
            ``ocr`` and ``structure`` sections.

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
    doc.close()

    extractor = create_extractor(settings)
    with tempfile.TemporaryDirectory() as work_dir:
        ocr_copy = Path(work_dir) / _OCR_COPY_NAME
        ocr_pages = add_text_layer(pdf_path, ocr_copy, settings.ocr, settings.scan)
        batch = extractor.extract_pages(ocr_copy if ocr_pages else pdf_path, 1, page_count)
    blocks = ParagraphMerger(settings.merge).merge(batch.blocks)
    blocks = StructureDetector(settings.structure).apply(blocks, outline)
    merged = batch.model_copy(update={"blocks": blocks})
    return assemble(source_info(pdf_path), page_count, [merged], extractor.name)
