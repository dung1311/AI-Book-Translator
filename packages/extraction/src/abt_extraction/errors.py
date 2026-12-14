"""Exceptions raised by the extraction package."""


class ExtractionError(Exception):
    """Base class for all extraction errors."""


class InvalidPdfError(ExtractionError):
    """Raised when a file cannot be opened or is not a PDF."""


class EncryptedPdfError(ExtractionError):
    """Raised when a PDF requires a password."""


class EmptyPdfError(ExtractionError):
    """Raised when a PDF has no pages."""


class InspectionConfigError(ExtractionError):
    """Raised when the inspection threshold file is unreadable or invalid."""


class LayoutModelError(ExtractionError):
    """Raised when the layout model files or the configured device are unavailable."""


class OcrModelError(ExtractionError):
    """Raised when the OCR model files, font or configured device are unavailable."""


class LayoutAnalysisError(ExtractionError):
    """Raised when Docling layout analysis fails or disagrees with the PDF structure."""


class AssemblyError(ExtractionError):
    """Raised when page batches are not contiguous or do not cover every page."""


class TableRecognitionError(ExtractionError):
    """Raised when the table recognition model cannot be called or returns a malformed reply."""
