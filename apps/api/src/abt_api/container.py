"""Application services shared by the route handlers."""

from dataclasses import dataclass
from datetime import datetime

from fastapi import Request

from abt_api.jobs import JobService
from abt_api.schemas import BookOut
from abt_library.infrastructure import Infrastructure
from abt_library.services.documents import BookStore
from abt_library.services.export import ExportService
from abt_library.services.glossary import GlossaryService
from abt_library.services.notes import NotesStore
from abt_library.services.profiles import ProfileStore, profile_key
from abt_library.services.proposals import ProposalStore
from abt_library.services.review import ReviewService
from abt_library.services.uploads import UploadService
from abt_library.settings import AppSettings
from abt_orchestration import JobStep
from abt_storage.models import Book

_ETA_STEPS = frozenset({JobStep.TRANSLATE, JobStep.RETRANSLATE})


@dataclass(frozen=True)
class Services:
    """Services of the running application.

    Attributes:
        settings: Application settings.
        infra: Backing service clients.
        books: Book store.
        profiles: Model profile store.
        uploads: Upload service.
        exporter: Export option validation.
        review: Review service.
        glossary: Glossary service.
        notes: Translation notes store.
        proposals: Proposed block translations.
        jobs: Workflow control.
    """

    settings: AppSettings
    infra: Infrastructure
    books: BookStore
    profiles: ProfileStore
    uploads: UploadService
    exporter: ExportService
    review: ReviewService
    glossary: GlossaryService
    notes: NotesStore
    proposals: ProposalStore
    jobs: JobService

    def book(self, book_id: str) -> Book:
        """Load a book.

        Raises:
            NotFoundError: If the book does not exist.
        """
        return self.books.get(book_id)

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
            has_translation=book.render_ir_key is not None,
            has_output=book.render_id is not None,
            web_research=book.web_research,
            review_glossary=book.review_glossary,
            prepared=book.prepared_at is not None,
            created_at=book.created_at,
            updated_at=book.updated_at,
        )


def services(request: Request) -> Services:
    """Return the services of the application handling a request."""
    return request.app.state.services
