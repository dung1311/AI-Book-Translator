"""Start, signal and await Temporal workflows of books."""

import asyncio
import contextlib
import dataclasses
import uuid
from collections.abc import Coroutine
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from temporalio.client import Client, WorkflowExecutionStatus, WorkflowFailureError, WorkflowHandle
from temporalio.service import RPCError

from abt_contracts.events import API_ORIGIN, Envelope, GlossaryApproved, make_event
from abt_library.errors import ConflictError
from abt_library.services.documents import BookStore, now
from abt_library.services.export import ExportOptions
from abt_library.services.profiles import ProfileStore
from abt_library.settings import AppSettings, JobSettings, Runtime
from abt_orchestration import (
    WORKFLOW_QUEUE,
    BlockInput,
    BookJobInput,
    JobKind,
    JobOptions,
    JobRef,
    JobStatus,
    JobStep,
    RenderInput,
    RetryOptions,
    RevisionInput,
    workflow_id,
)
from abt_orchestration.workflows import (
    BookJobWorkflow,
    RenderWorkflow,
    RetranslateBlockWorkflow,
    RevisionWorkflow,
)
from abt_storage.models import AddressTerm, Book, GlossaryTerm, Job, Render

ACTIVE_STATUSES = frozenset({JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.PAUSED})


def job_options(
    settings: JobSettings, prepare_timeout_s: float, runtime: Runtime, cloud_concurrency: int
) -> JobOptions:
    """Convert the job settings into workflow options.

    Args:
        settings: Job settings.
        prepare_timeout_s: Longest preparation activity.
        runtime: Selected local runtime, whose batch concurrency applies to the local
            profile.
        cloud_concurrency: Batch concurrency of the cloud profile.

    Returns:
        Workflow options.
    """
    retry = settings.retry
    concurrency = settings.batch_concurrency
    return JobOptions(
        batch_concurrency={"local": concurrency[runtime], "cloud": cloud_concurrency},
        extract_timeout_s=settings.extract_timeout_s,
        prepare_timeout_s=prepare_timeout_s,
        batch_timeout_s=settings.batch_timeout_s,
        render_timeout_s=settings.render_timeout_s,
        short_timeout_s=settings.short_timeout_s,
        heartbeat_timeout_s=settings.heartbeat_timeout_s,
        retry=RetryOptions(
            initial_interval_s=retry.initial_interval_s,
            backoff=retry.backoff,
            max_interval_s=retry.max_interval_s,
            max_attempts=retry.max_attempts,
        ),
    )


class JobService:
    """Run the workflows of books through a Temporal client."""

    @property
    def client(self) -> Client:
        """Connected Temporal client."""
        return self._client

    def __init__(
        self,
        client: Client,
        sessions: sessionmaker[Session],
        books: BookStore,
        profiles: ProfileStore,
        settings: AppSettings,
    ) -> None:
        """Create the service.

        Args:
            client: Connected Temporal client.
            sessions: Database session factory.
            books: Book store.
            profiles: Model profile store.
            settings: Application settings.
        """
        self._client = client
        self._sessions = sessions
        self._books = books
        self._profiles = profiles
        self._jobs = settings.jobs
        self._prepare_timeout_s = settings.preparation.timeout_s
        self._wait = timedelta(seconds=settings.jobs.wait_timeout_s)

    def _options(self) -> JobOptions:
        """Return workflow options for the local runtime selected now."""
        state = self._profiles.load()
        return job_options(
            self._jobs, self._prepare_timeout_s, state.local.runtime, state.cloud.concurrency
        )

    def _new_job(self, book: Book, kind: JobKind, config: dict[str, Any]) -> JobRef:
        """Record a new job of a book and return its reference."""
        job_id = uuid.uuid4().hex
        with self._sessions.begin() as session:
            session.add(
                Job(
                    id=job_id,
                    book_id=book.id,
                    kind=kind,
                    workflow_id=workflow_id(kind, job_id),
                    status=JobStatus.QUEUED,
                    config=config,
                    requests=0,
                    tokens_in=0,
                    tokens_out=0,
                    created_at=now(),
                    finished_at=None,
                )
            )
        return JobRef(book_id=book.id, job_id=job_id)

    async def _execute(self, job: JobRef, run: Coroutine[Any, Any, Any]) -> None:
        """Await a workflow run and record the final status of its job.

        Raises:
            WorkflowFailureError: If the workflow failed.
        """
        try:
            await run
        except WorkflowFailureError:
            self._finish_job(job, JobStatus.FAILED)
            raise
        self._finish_job(job, JobStatus.DONE)

    def _finish_job(self, job: JobRef, status: JobStatus) -> None:
        """Set the final status of a job row."""
        with self._sessions.begin() as session:
            row = session.get(Job, job.job_id)
            if row is not None:
                row.status = status
                row.finished_at = now()

    def _handle(self, book: Book) -> WorkflowHandle[Any, Any] | None:
        """Return the handle of a book's current book job, or ``None`` when none."""
        if book.workflow_id is None:
            return None
        return self._client.get_workflow_handle(book.workflow_id)

    async def is_running(self, book: Book) -> bool:
        """Return whether the book job workflow of a book is running."""
        handle = self._handle(book)
        if handle is None:
            return False
        try:
            description = await handle.describe()
        except RPCError:
            return False
        return description.status == WorkflowExecutionStatus.RUNNING

    async def start_book(self, book: Book, reextract: bool = False) -> None:
        """Start the pipeline workflow of a book.

        Args:
            book: Book to process.
            reextract: Whether the pipeline extracts the book again first.

        Raises:
            ConflictError: If its workflow is already running.
        """
        if await self.is_running(book):
            raise ConflictError("The job is already queued or running")
        job = self._new_job(book, JobKind.BOOK, {"profile": book.profile, "model": book.model})
        wid = workflow_id(JobKind.BOOK, job.job_id)
        self._books.update(
            book.id,
            status=JobStatus.QUEUED,
            step=None,
            message="",
            progress_done=0,
            progress_total=0,
            workflow_id=wid,
        )
        await self._client.start_workflow(
            BookJobWorkflow.run,
            BookJobInput(
                job=job,
                profile=book.profile,
                review_notes=book.review_glossary,
                options=self._options(),
                reextract=reextract,
            ),
            id=wid,
            task_queue=WORKFLOW_QUEUE,
        )

    async def prepare_again(self, book: Book) -> None:
        """Clear a book's preparation and run its pipeline again.

        A pipeline waiting for the review of its notes is cancelled first.

        Raises:
            ConflictError: If another job of the book is active.
            TimeoutError: If the waiting pipeline does not stop within the wait timeout.
        """
        if book.status == JobStatus.PAUSED and book.step == JobStep.PREPARE:
            if await self.is_running(book):
                handle = await self._running_handle(book)
                await handle.cancel()
                with contextlib.suppress(WorkflowFailureError):
                    await asyncio.wait_for(handle.result(), self._wait.total_seconds())
            book = self._books.get(book.id)
        await self._ensure_idle(book)
        self._books.update(book.id, prepared_at=None)
        await self.start_book(self._books.get(book.id))

    async def extract_again(self, book: Book) -> None:
        """Extract an idle book again and run its pipeline.

        Raises:
            ConflictError: If a job of the book is active or it was never extracted.
        """
        await self._ensure_idle(book)
        if book.source_ir_key is None:
            raise ConflictError("The book has not been extracted yet")
        await self.start_book(book, reextract=True)

    async def pause(self, book: Book) -> None:
        """Ask the running pipeline of a book to pause.

        Raises:
            ConflictError: If no pipeline is running.
        """
        handle = await self._running_handle(book)
        await handle.signal(BookJobWorkflow.pause)
        self._books.update(book.id, status=JobStatus.PAUSED)

    async def resume(self, book: Book) -> None:
        """Resume a paused pipeline, or start a new one when none is running."""
        if await self.is_running(book):
            handle = await self._running_handle(book)
            await handle.signal(BookJobWorkflow.resume)
            events = (
                self._approval_events(book)
                if book.status == JobStatus.PAUSED and book.step == JobStep.PREPARE
                else []
            )
            self._books.update(book.id, events=events, status=JobStatus.RUNNING)
            return
        await self.start_book(book)

    def _approval_events(self, book: Book) -> list[Envelope]:
        """Return the ``GlossaryApproved`` event of a book waiting for notes review."""
        with self._sessions() as session:
            job_id = session.scalar(select(Job.id).where(Job.workflow_id == book.workflow_id))
            terms = session.scalar(
                select(func.count())
                .select_from(GlossaryTerm)
                .where(GlossaryTerm.book_id == book.id)
            )
            address = session.scalar(
                select(func.count()).select_from(AddressTerm).where(AddressTerm.book_id == book.id)
            )
        approved = GlossaryApproved(
            job_id=job_id or "", term_count=terms or 0, address_count=address or 0
        )
        return [make_event(approved, book.id, book.workflow_id or API_ORIGIN)]

    async def cancel(self, book: Book) -> None:
        """Cancel the running pipeline of a book.

        Raises:
            ConflictError: If no pipeline is running.
        """
        handle = await self._running_handle(book)
        await handle.cancel()

    async def set_profile(self, book: Book) -> None:
        """Send a running pipeline the book's current profile."""
        if await self.is_running(book):
            handle = await self._running_handle(book)
            await handle.signal(BookJobWorkflow.set_profile, book.profile)

    async def terminate(self, book: Book) -> None:
        """Stop the running pipeline of a book immediately, if any."""
        if await self.is_running(book):
            handle = await self._running_handle(book)
            await handle.terminate("Book deleted")

    async def start_revision(
        self, book: Book, block_ids: list[str], note: str, propose: bool
    ) -> None:
        """Start a workflow translating blocks again.

        Args:
            book: Book row.
            block_ids: Blocks to translate again.
            note: Revision note.
            propose: Whether the new translations wait for the user as proposals.

        Raises:
            ConflictError: If the book's pipeline is running.
        """
        await self._ensure_idle(book)
        job = self._new_job(book, JobKind.REVISION, {"block_ids": block_ids, "note": note})
        self._books.update(book.id, status=JobStatus.QUEUED, step=None, message="")
        await self._client.start_workflow(
            RevisionWorkflow.run,
            RevisionInput(
                job=job,
                profile=book.profile,
                block_ids=block_ids,
                note=note,
                options=self._options(),
                propose=propose,
            ),
            id=workflow_id(JobKind.REVISION, job.job_id),
            task_queue=WORKFLOW_QUEUE,
        )

    async def retranslate_block(self, book: Book, block_id: str, note: str) -> None:
        """Translate one block again without the cache and wait for the result.

        Raises:
            ConflictError: If the book's pipeline is running.
        """
        await self._ensure_idle(book)
        job = self._new_job(book, JobKind.BLOCK, {"block_id": block_id})
        await self._execute(
            job,
            self._client.execute_workflow(
                RetranslateBlockWorkflow.run,
                BlockInput(
                    job=job,
                    profile=book.profile,
                    block_id=block_id,
                    note=note,
                    options=self._options(),
                ),
                id=workflow_id(JobKind.BLOCK, job.job_id),
                task_queue=WORKFLOW_QUEUE,
                execution_timeout=self._wait,
            ),
        )

    async def render(self, book: Book, options: ExportOptions) -> str:
        """Render a book with layout options and wait for the result.

        Returns:
            Identifier of the new render.

        Raises:
            ConflictError: If the book's pipeline is running or it has no translation.
        """
        await self._ensure_idle(book)
        if book.render_ir_key is None:
            raise ConflictError(f"Book {book.id} has no translation yet")
        job = self._new_job(book, JobKind.RENDER, {"options": dataclasses.asdict(options)})
        render_id = uuid.uuid4().hex
        with self._sessions.begin() as session:
            session.add(
                Render(
                    id=render_id,
                    book_id=book.id,
                    options=dataclasses.asdict(options),
                    render_ir_key=book.render_ir_key,
                    qa_report=None,
                    created_at=now(),
                )
            )
        await self._execute(
            job,
            self._client.execute_workflow(
                RenderWorkflow.run,
                RenderInput(job=job, render_id=render_id, options=self._options()),
                id=workflow_id(JobKind.RENDER, job.job_id),
                task_queue=WORKFLOW_QUEUE,
                execution_timeout=self._wait,
            ),
        )
        return render_id

    async def _ensure_idle(self, book: Book) -> None:
        """Raise ``ConflictError`` while a job of the book is active."""
        if book.status in ACTIVE_STATUSES or await self.is_running(book):
            raise ConflictError("Wait until the running job of this book finishes")

    async def _running_handle(self, book: Book) -> WorkflowHandle[Any, Any]:
        """Return the handle of the running pipeline of a book.

        Raises:
            ConflictError: If no pipeline is running.
        """
        handle = self._handle(book)
        if handle is None or not await self.is_running(book):
            raise ConflictError("The job is not running")
        return handle
