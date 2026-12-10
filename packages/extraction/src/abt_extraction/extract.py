"""Whole-book extraction producing a BookDocument."""

from pathlib import Path

from abt_contracts.ir.book import BookDocument
from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.assemble import assemble
from abt_extraction.backends import create_extractor
from abt_extraction.inspect.inspector import open_pdf, source_info
from abt_extraction.merge import ParagraphMerger


def extract_book(pdf_path: Path, settings: InspectionSettings) -> BookDocument:
    """Extract every page of a PDF in a single batch, join continued paragraphs and
    assemble the document.

    Args:
        pdf_path: Path to the PDF file.
        settings: Settings providing the ``layout``, ``extract`` and ``merge`` sections.

    Returns:
        The assembled document.

    Raises:
        InvalidPdfError: If the file cannot be opened or is not a PDF.
        EncryptedPdfError: If the PDF requires a password.
        EmptyPdfError: If the PDF has no pages.
        InspectionConfigError: If the configured backend is unknown.
        LayoutModelError: If the layout model files or device are unavailable.
        LayoutAnalysisError: If layout analysis fails.
        AssemblyError: If the extracted batches do not cover every page.
    """
    doc = open_pdf(pdf_path)
    page_count = doc.page_count
    doc.close()

    extractor = create_extractor(settings)
    batch = extractor.extract_pages(pdf_path, 1, page_count)
    merged = batch.model_copy(
        update={"blocks": ParagraphMerger(settings.merge).merge(batch.blocks)}
    )
    return assemble(source_info(pdf_path), page_count, [merged], extractor.name)
