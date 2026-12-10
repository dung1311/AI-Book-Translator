"""Storage and inspection of uploaded PDFs."""

import dataclasses
import hashlib
import json
import tempfile
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pymupdf
import regex

from abt_library import keys
from abt_library.errors import InvalidRequestError, NotFoundError
from abt_library.infrastructure import Infrastructure
from abt_library.settings import AppSettings
from abt_storage.blobs import ObjectNotFoundError

_COPY_CHUNK_BYTES = 1 << 20
_PDF_MAGIC = b"%PDF-"
_UPLOADS_DIR = "uploads"
_UPLOAD_ID = regex.compile(r"[0-9a-f]{32}")
_LETTER = regex.compile(r"\p{L}")
_WORD = regex.compile(r"\p{L}+")


@dataclass(frozen=True)
class UploadInfo:
    """Facts about an uploaded PDF.

    Attributes:
        upload_id: Identifier of the stored upload.
        file_name: Original file name.
        size_bytes: File size.
        page_count: Number of pages.
        has_text_layer: Whether the probed pages contain text.
        title: Title from the PDF metadata, empty when absent.
        author: Author from the PDF metadata, empty when absent.
        detected_lang: Detected source language name, or ``None``.
        sha256: SHA-256 of the file.
    """

    upload_id: str
    file_name: str
    size_bytes: int
    page_count: int
    has_text_layer: bool
    title: str
    author: str
    detected_lang: str | None
    sha256: str


class UploadService:
    """Store uploaded PDFs and read their metadata."""

    def __init__(self, infra: Infrastructure, settings: AppSettings) -> None:
        """Create the service.

        Args:
            infra: Backing service clients.
            settings: Application settings.
        """
        self._infra = infra
        self._settings = settings
        self._local_dir = settings.infrastructure.work_dir / _UPLOADS_DIR
        self._letters = [
            (option.name, regex.compile(option.letters), set(option.stopwords))
            for option in settings.languages.options
        ]

    def store(self, stream: BinaryIO, file_name: str) -> UploadInfo:
        """Save an uploaded PDF to object storage and inspect it.

        Args:
            stream: Uploaded file content.
            file_name: Original file name.

        Returns:
            Facts about the PDF.

        Raises:
            InvalidRequestError: If the file is too large, is not a PDF, or cannot be
                opened.
        """
        upload_id = uuid.uuid4().hex
        self._local_dir.mkdir(parents=True, exist_ok=True)
        limit = self._settings.upload.max_bytes
        size = 0
        digest = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=self._local_dir, suffix=".pdf", delete=False) as out:
            target = Path(out.name)
            while chunk := stream.read(_COPY_CHUNK_BYTES):
                size += len(chunk)
                if size > limit:
                    out.close()
                    target.unlink()
                    raise InvalidRequestError(f"File is larger than {limit} bytes")
                digest.update(chunk)
                out.write(chunk)
        try:
            with target.open("rb") as handle:
                magic = handle.read(len(_PDF_MAGIC))
            if magic != _PDF_MAGIC:
                raise InvalidRequestError(f"{file_name} is not a PDF file")
            try:
                info = self._inspect(upload_id, target, file_name, size, digest.hexdigest())
            except (RuntimeError, ValueError) as exc:
                raise InvalidRequestError(f"Cannot open {file_name}: {exc}") from exc
            self._infra.store.put_file(keys.upload_pdf(upload_id), target, keys.SOURCE_PDF_TYPE)
        finally:
            target.unlink(missing_ok=True)
        self._infra.store.put_bytes(
            keys.upload_info(upload_id),
            json.dumps(dataclasses.asdict(info), ensure_ascii=False).encode("utf-8"),
            keys.JSON_TYPE,
        )
        return info

    def info(self, upload_id: str) -> UploadInfo:
        """Return the facts recorded for a stored upload.

        Raises:
            NotFoundError: If the upload does not exist.
        """
        if not _UPLOAD_ID.fullmatch(upload_id):
            raise NotFoundError(f"Upload {upload_id} not found")
        try:
            data = self._infra.store.get_bytes(keys.upload_info(upload_id))
        except ObjectNotFoundError as exc:
            raise NotFoundError(f"Upload {upload_id} not found") from exc
        return UploadInfo(**json.loads(data))

    def adopt(self, upload_id: str, book_id: str) -> None:
        """Move an upload to a book's keys and store its cover thumbnail.

        Args:
            upload_id: Stored upload.
            book_id: Book receiving the PDF.

        Raises:
            NotFoundError: If the upload does not exist.
        """
        self.info(upload_id)
        store = self._infra.store
        store.copy(keys.upload_pdf(upload_id), keys.source_pdf(book_id))
        store.delete(keys.upload_pdf(upload_id))
        store.delete(keys.upload_info(upload_id))
        pdf = self._infra.objects.path(keys.source_pdf(book_id))
        with pymupdf.open(pdf) as document:
            page = document[0]
            zoom = self._settings.upload.thumbnail_width_px / page.rect.width
            image = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
        store.put_bytes(keys.thumbnail(book_id), image, keys.PNG_TYPE)

    def _inspect(
        self, upload_id: str, path: Path, file_name: str, size: int, sha256: str
    ) -> UploadInfo:
        """Read page count, metadata, text layer presence and language of a PDF."""
        upload = self._settings.upload
        probe = max(upload.text_probe_pages, upload.language_probe_pages)
        with pymupdf.open(path) as document:
            metadata = document.metadata or {}
            pages = range(min(probe, document.page_count))
            texts = [str(document[index].get_text("text")) for index in pages]
            page_count = document.page_count
        text_pages = texts[: upload.text_probe_pages]
        lang_text = "\n".join(texts[: upload.language_probe_pages])
        return UploadInfo(
            upload_id=upload_id,
            file_name=file_name,
            size_bytes=size,
            page_count=page_count,
            has_text_layer=any(_LETTER.search(text) for text in text_pages),
            title=(metadata.get("title") or "").strip(),
            author=(metadata.get("author") or "").strip(),
            detected_lang=self._detect_language(lang_text),
            sha256=sha256,
        )

    def _detect_language(self, text: str) -> str | None:
        """Detect the language of a text by script share, then by stopword hits.

        Args:
            text: Text of the probed pages.

        Returns:
            Language name, or ``None`` when the text has no letters or no stopword hits.
        """
        letters = len(_LETTER.findall(text))
        if letters == 0:
            return None
        threshold = self._settings.languages.min_script_share
        for name, pattern, stopwords in self._letters:
            if not stopwords and len(pattern.findall(text)) / letters >= threshold:
                return name
        words = Counter(word.lower() for word in _WORD.findall(text))
        hits = {
            name: sum(words[word] for word in stopwords)
            for name, _pattern, stopwords in self._letters
            if stopwords
        }
        best = max(hits, key=lambda name: hits[name], default=None)
        return best if best is not None and hits[best] > 0 else None
