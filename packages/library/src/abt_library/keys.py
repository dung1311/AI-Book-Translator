"""Object keys of the files stored for uploads and books."""

import uuid

SOURCE_PDF_TYPE = "application/pdf"
PNG_TYPE = "image/png"
JSON_TYPE = "application/json"
HTML_TYPE = "text/html; charset=utf-8"


def upload_pdf(upload_id: str) -> str:
    """Key of an uploaded PDF that is not a book yet."""
    return f"uploads/{upload_id}.pdf"


def upload_info(upload_id: str) -> str:
    """Key of the inspection facts of an upload."""
    return f"uploads/{upload_id}.json"


def book_prefix(book_id: str) -> str:
    """Key prefix of every object of a book."""
    return f"books/{book_id}/"


def source_pdf(book_id: str) -> str:
    """Key of a book's PDF."""
    return f"{book_prefix(book_id)}source.pdf"


def thumbnail(book_id: str) -> str:
    """Key of a book's cover thumbnail."""
    return f"{book_prefix(book_id)}thumbnail.png"


def source_ir(book_id: str, version: str) -> str:
    """Key of a book's source IR written by one extraction run."""
    return f"{book_prefix(book_id)}versions/{version}/source.ir.json"


def new_render_ir(book_id: str) -> str:
    """Return a fresh key for a render IR snapshot of a book."""
    return f"{book_prefix(book_id)}render/{uuid.uuid4().hex}.json"


def render_output(book_id: str, render_id: str, name: str) -> str:
    """Key of an output file of one render."""
    return f"{book_prefix(book_id)}renders/{render_id}/{name}"
