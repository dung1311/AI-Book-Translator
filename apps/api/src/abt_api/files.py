"""File layout of the books stored by the application."""

from dataclasses import dataclass
from pathlib import Path

from abt_rendering.render import BOOK_HTML_NAME, BOOK_PDF_NAME, REVIEW_HTML_NAME
from abt_translation.cli import RENDER_IR_FILE_NAME
from abt_translation.translator import CACHE_FILE_NAME

SOURCE_IR_FILE_NAME = "source.ir.json"
_BOOKS_DIR = "books"
_UPLOADS_DIR = "uploads"
_SOURCE_PDF = "source.pdf"
_THUMBNAIL = "thumbnail.png"
_WORK_DIR = "work"
_EXPORT_DIR = "export"
_EXTRACT_LOG = "extract.log"


@dataclass(frozen=True)
class BookFiles:
    """Paths of one book's files.

    Attributes:
        root: Book directory.
    """

    root: Path

    @property
    def source_pdf(self) -> Path:
        """Uploaded PDF."""
        return self.root / _SOURCE_PDF

    @property
    def thumbnail(self) -> Path:
        """Cover thumbnail PNG."""
        return self.root / _THUMBNAIL

    @property
    def work_dir(self) -> Path:
        """Directory of intermediate pipeline files."""
        return self.root / _WORK_DIR

    @property
    def source_ir(self) -> Path:
        """Source IR written by extraction."""
        return self.work_dir / SOURCE_IR_FILE_NAME

    @property
    def render_ir(self) -> Path:
        """Render IR with the current translations."""
        return self.work_dir / RENDER_IR_FILE_NAME

    @property
    def cache(self) -> Path:
        """Translation cache."""
        return self.work_dir / CACHE_FILE_NAME

    @property
    def extract_log(self) -> Path:
        """Output of the extraction process."""
        return self.work_dir / _EXTRACT_LOG

    @property
    def export_dir(self) -> Path:
        """Directory of rendered output files."""
        return self.root / _EXPORT_DIR

    @property
    def book_pdf(self) -> Path:
        """Translated PDF."""
        return self.export_dir / BOOK_PDF_NAME

    @property
    def book_html(self) -> Path:
        """Translated HTML."""
        return self.export_dir / BOOK_HTML_NAME

    @property
    def review_html(self) -> Path:
        """Side-by-side review page."""
        return self.export_dir / REVIEW_HTML_NAME


@dataclass(frozen=True)
class DataLayout:
    """Directories of the application data.

    Attributes:
        root: Data directory.
    """

    root: Path

    def book(self, book_id: str) -> BookFiles:
        """Return the file layout of a book."""
        return BookFiles(self.root / _BOOKS_DIR / book_id)

    def upload(self, upload_id: str) -> Path:
        """Return the path of an uploaded PDF waiting to become a book."""
        return self.root / _UPLOADS_DIR / f"{upload_id}.pdf"
