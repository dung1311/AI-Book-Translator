"""Application services shared by the route handlers."""

from dataclasses import dataclass
from datetime import datetime

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from abt_api.errors import NotFoundError
from abt_api.files import DataLayout
from abt_api.jobs import JobRunner, JobStep
from abt_api.schemas import BookOut
from abt_api.services.export import ExportService
from abt_api.services.glossary import GlossaryService
from abt_api.services.profiles import ProfileStore, profile_key
from abt_api.services.review import ReviewService
from abt_api.services.translation import TranslatorFactory
from abt_api.services.uploads import UploadService
from abt_api.settings import AppSettings
from abt_storage.models import Book

_ETA_STEPS = frozenset({JobStep.TRANSLATE, JobStep.RETRANSLATE})


@dataclass(frozen=True)
class Services:
    """Services of the running application.

    Attributes:
        settings: Application settings.
        sessions: Database session factory.
        layout: Data directory layout.
        profiles: Model profile store.
        uploads: Upload service.
        translators: Translator factory.
        exporter: Export service.
        review: Review service.
        glossary: Glossary service.
        runner: Background job runner.
    """

    settings: AppSettings
    sessions: sessionmaker[Session]
    layout: DataLayout
    profiles: ProfileStore
    uploads: UploadService
    translators: TranslatorFactory
    exporter: ExportService
    review: ReviewService
    glossary: GlossaryService
    runner: JobRunner

    def book(self, book_id: str) -> Book:
        """Load a book.

        Raises:
            NotFoundError: If the book does not exist.
        """
        with self.sessions() as session:
            book = session.get(Book, book_id)
        if book is None:
            raise NotFoundError(f"Book {book_id} not found")
        return book

    def book_out(self, book: Book, now: datetime) -> BookOut:
        """Convert a book row into its API model.

        Args:
            book: Book row.
            now: Current UTC time used for the remaining time estimate.

        Returns:
            API model of the book.
        """
        eta: int | None = None
        if (
            book.step in _ETA_STEPS
            and book.step_started_at is not None
            and 0 < book.progress_done < book.progress_total
        ):
            elapsed = (now - book.step_started_at).total_seconds()
            rate = elapsed / book.progress_done
            eta = round(rate * (book.progress_total - book.progress_done))
        files = self.layout.book(book.id)
        return BookOut(
            id=book.id,
            title=book.title,
            author=book.author,
            file_name=book.file_name,
            page_count=book.page_count,
            genre=book.genre,
            source_lang=book.source_lang,
            profile=book.profile,
            profile_label=self.profiles.label(profile_key(book.profile)),
            model=book.model,
            status=book.status,
            step=book.step,
            progress_done=book.progress_done,
            progress_total=book.progress_total,
            eta_s=eta,
            message=book.message,
            translated_count=book.translated_count,
            failed_count=book.failed_count,
            review_count=book.review_count,
            has_translation=files.render_ir.exists(),
            has_output=files.book_pdf.exists(),
            created_at=book.created_at,
            updated_at=book.updated_at,
        )


def services(request: Request) -> Services:
    """Return the services of the application handling a request."""
    return request.app.state.services
