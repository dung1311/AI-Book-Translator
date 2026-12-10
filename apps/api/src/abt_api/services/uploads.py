"""Storage and inspection of uploaded PDFs."""

import dataclasses
import json
import shutil
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pymupdf
import regex

from abt_api.errors import InvalidRequestError, NotFoundError
from abt_api.files import DataLayout
from abt_api.settings import AppSettings

_COPY_CHUNK_BYTES = 1 << 20
_PDF_MAGIC = b"%PDF-"
_INFO_SUFFIX = ".json"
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
    """

    upload_id: str
    file_name: str
    size_bytes: int
    page_count: int
    has_text_layer: bool
    title: str
    author: str
    detected_lang: str | None


class UploadService:
    """Store uploaded PDFs and read their metadata."""

    def __init__(self, layout: DataLayout, settings: AppSettings) -> None:
        """Create the service.

        Args:
            layout: Data directory layout.
            settings: Application settings.
        """
        self._layout = layout
        self._settings = settings
        self._letters = [
            (option.name, regex.compile(option.letters), set(option.stopwords))
            for option in settings.languages.options
        ]

    def store(self, stream: BinaryIO, file_name: str) -> UploadInfo:
        """Save an uploaded PDF and inspect it.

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
        target = self._layout.upload(upload_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        limit = self._settings.upload.max_bytes
        size = 0
        with target.open("wb") as handle:
            while chunk := stream.read(_COPY_CHUNK_BYTES):
                size += len(chunk)
                if size > limit:
                    handle.close()
                    target.unlink()
                    raise InvalidRequestError(f"File is larger than {limit} bytes")
                handle.write(chunk)
        with target.open("rb") as handle:
            magic = handle.read(len(_PDF_MAGIC))
        if magic != _PDF_MAGIC:
            target.unlink()
            raise InvalidRequestError(f"{file_name} is not a PDF file")
        try:
            info = self._inspect(upload_id, target, file_name, size)
        except (RuntimeError, ValueError) as exc:
            target.unlink()
            raise InvalidRequestError(f"Cannot open {file_name}: {exc}") from exc
        target.with_suffix(_INFO_SUFFIX).write_text(
            json.dumps(dataclasses.asdict(info), ensure_ascii=False), encoding="utf-8"
        )
        return info

    def info(self, upload_id: str) -> UploadInfo:
        """Return the facts recorded for a stored upload.

        Raises:
            NotFoundError: If the upload does not exist.
        """
        path = self.path(upload_id).with_suffix(_INFO_SUFFIX)
        return UploadInfo(**json.loads(path.read_text(encoding="utf-8")))

    def path(self, upload_id: str) -> Path:
        """Return the path of a stored upload.

        Raises:
            NotFoundError: If the upload does not exist.
        """
        if not regex.fullmatch(r"[0-9a-f]{32}", upload_id):
            raise NotFoundError(f"Upload {upload_id} not found")
        path = self._layout.upload(upload_id)
        if not path.exists():
            raise NotFoundError(f"Upload {upload_id} not found")
        return path

    def adopt(self, upload_id: str, target: Path, thumbnail: Path) -> None:
        """Move an upload into a book directory and write its cover thumbnail.

        Args:
            upload_id: Stored upload.
            target: Destination PDF path.
            thumbnail: Destination thumbnail path.

        Raises:
            NotFoundError: If the upload does not exist.
        """
        source = self.path(upload_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, target)
        source.with_suffix(_INFO_SUFFIX).unlink(missing_ok=True)
        with pymupdf.open(target) as document:
            page = document[0]
            zoom = self._settings.upload.thumbnail_width_px / page.rect.width
            page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).save(thumbnail)

    def _inspect(self, upload_id: str, path: Path, file_name: str, size: int) -> UploadInfo:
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
