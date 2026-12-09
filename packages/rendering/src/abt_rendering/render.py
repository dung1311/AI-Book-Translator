"""Rendering of a render IR into HTML and PDF files."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import weasyprint

from abt_contracts.ir.rendering import RenderSettings
from abt_contracts.ir.translation import RenderDocument
from abt_rendering.crops import PdfCropper
from abt_rendering.errors import RenderInputError
from abt_rendering.html import HtmlBuilder

SUPPORTED_RENDER_MAJOR = "1"
BOOK_HTML_NAME = "book.html"
BOOK_PDF_NAME = "book.pdf"
REVIEW_HTML_NAME = "review.html"
_HASH_CHUNK_BYTES = 1 << 20


@dataclass(frozen=True)
class RenderOutputs:
    """Paths of the rendered files.

    Attributes:
        book_html: Translated book as HTML.
        book_pdf: Translated book as PDF.
        review_html: Side-by-side review page.
    """

    book_html: Path
    book_pdf: Path
    review_html: Path


def load_render_ir(path: Path) -> RenderDocument:
    """Read and validate a render IR file.

    Args:
        path: Path to ``render.ir.json``.

    Returns:
        The render document.

    Raises:
        RenderInputError: If the file cannot be read, is invalid, or has an unsupported
            major schema version.
    """
    try:
        document = RenderDocument.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RenderInputError(f"Cannot read render IR {path}: {exc}") from exc
    if document.schema_version.split(".")[0] != SUPPORTED_RENDER_MAJOR:
        raise RenderInputError(
            f"Unsupported render IR schema {document.schema_version}; "
            f"expected major {SUPPORTED_RENDER_MAJOR}"
        )
    return document


def _sha256(path: Path) -> str:
    """Return the hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def render(
    document: RenderDocument, pdf_path: Path, settings: RenderSettings, out_dir: Path
) -> RenderOutputs:
    """Write the translated book as HTML and PDF, and the review page as HTML.

    Args:
        document: Render document.
        pdf_path: Source PDF the document was extracted from.
        settings: Render settings.
        out_dir: Output directory, created when missing.

    Returns:
        Paths of the written files.

    Raises:
        RenderInputError: If the PDF does not match the document's source digest.
    """
    if _sha256(pdf_path) != document.source.sha256:
        raise RenderInputError(f"{pdf_path} is not the source PDF of this render IR")
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = RenderOutputs(
        book_html=out_dir / BOOK_HTML_NAME,
        book_pdf=out_dir / BOOK_PDF_NAME,
        review_html=out_dir / REVIEW_HTML_NAME,
    )
    with PdfCropper(pdf_path, settings.image_dpi) as cropper:
        builder = HtmlBuilder(settings, cropper)
        book_html = builder.book(document)
        review_html = builder.review(document)
    outputs.book_html.write_text(book_html, encoding="utf-8")
    outputs.review_html.write_text(review_html, encoding="utf-8")
    weasyprint.HTML(string=book_html).write_pdf(outputs.book_pdf)
    return outputs
