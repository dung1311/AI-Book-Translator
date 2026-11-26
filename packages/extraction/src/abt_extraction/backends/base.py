"""Extractor backend interface."""

from pathlib import Path
from typing import Protocol

from abt_contracts.ir.extraction import BatchExtraction


class Extractor(Protocol):
    """Backend that extracts blocks from a contiguous page range of a PDF."""

    name: str

    def extract_pages(self, pdf_path: Path, first_page: int, last_page: int) -> BatchExtraction:
        """Extract blocks in reading order from a page range.

        Args:
            pdf_path: Path to the PDF file.
            first_page: First 1-based page of the range.
            last_page: Last 1-based page of the range, inclusive.

        Returns:
            The extracted blocks of the range.

        Raises:
            ExtractionError: If extraction fails.
        """
        ...
