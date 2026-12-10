"""Background execution of book translation jobs."""

import collections
import dataclasses
import json
import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from abt_api.errors import AppError
from abt_api.files import BookFiles, DataLayout
from abt_api.services.documents import (
    RETRANSLATE,
    BookLocks,
    counts,
    manual_texts,
    manual_translation,
    now,
    read_render_ir,
    read_source_ir,
    replace_translations,
    write_render_ir,
)
from abt_api.services.export import ExportService
from abt_api.services.translation import TranslatorFactory
from abt_api.settings import AppSettings
from abt_contracts.ir.translation import BlockTranslation
from abt_storage.models import BlockRevision, Book
from abt_translation.errors import TranslationStopped

QA_FILE_NAME = "qa.json"
_EXTRACT_MODULE = "abt_extraction.cli"
_PROCESS_POLL_S = 0.5
_LOG_TAIL_CHARS = 600

_log = logging.getLogger(__name__)


class JobStatus(StrEnum):
    """State of a book's job."""

    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    DONE = "done"
    FAILED = "failed"


class JobStep(StrEnum):
    """Pipeline step of a running job."""

    EXTRACT = "extract"
    TRANSLATE = "translate"
    RENDER = "render"
    RETRANSLATE = "retranslate"


ACTIVE_STATUSES = frozenset({JobStatus.QUEUED, JobStatus.RUNNING})


class TaskKind(StrEnum):
    """Kind of queued work."""

    PIPELINE = "pipeline"
    RETRANSLATE = "retranslate"


@dataclass(frozen=True)
class Task:
    """Queued work for one book.

    Attributes:
        book_id: Book identifier.
        kind: Work kind.
        block_ids: Blocks to translate again, for ``retranslate`` tasks.
        note: Revision note, for ``retranslate`` tasks.
    """

    book_id: str
    kind: TaskKind
    block_ids: tuple[str, ...] = ()
    note: str = ""


class _StopReason(StrEnum):
    """Reason a running task was asked to stop."""

    PAUSE = "pause"
    CANCEL = "cancel"
    RESTART = "restart"
    DELETE = "delete"
    SHUTDOWN = "shutdown"


class _Stopped(Exception):
    """The running task stopped on request."""


class JobRunner:
    """Run book tasks one at a time on a background thread."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        layout: DataLayout,
        settings: AppSettings,
        translators: TranslatorFactory,
        exporter: ExportService,
        locks: BookLocks,
    ) -> None:
        """Create a runner.

        Args:
            sessions: Database session factory.
            layout: Data directory layout.
            settings: Application settings.
            translators: Translator factory.
            exporter: Export service used by the render step.
            locks: Render IR locks.
        """
        self._sessions = sessions
        self._layout = layout
        self._settings = settings
        self._translators = translators
        self._exporter = exporter
        self._locks = locks
        self._queue: collections.deque[Task] = collections.deque()
        self._condition = threading.Condition()
        self._current: Task | None = None
        self._stop_reason: _StopReason | None = None
        self._process: subprocess.Popen[bytes] | None = None
        self._thread = threading.Thread(target=self._loop, name="job-runner", daemon=True)
        self._closing = False

    def start(self) -> None:
        """Queue the books left queued or running by a previous server run and start."""
        with self._sessions.begin() as session:
            books = session.scalars(
                select(Book)
                .where(Book.status.in_([status.value for status in ACTIVE_STATUSES]))
                .order_by(Book.created_at)
            ).all()
            for book in books:
                book.status = JobStatus.QUEUED
                book.updated_at = now()
                self._queue.append(Task(book.id, TaskKind.PIPELINE))
        self._thread.start()

    def close(self) -> None:
        """Stop the running task and the background thread."""
        with self._condition:
            self._closing = True
            self._request_stop(_StopReason.SHUTDOWN)
            self._condition.notify_all()
        self._thread.join()

    def submit(self, task: Task, first: bool = False) -> None:
        """Queue a task and mark its book as queued.

        Args:
            task: Task to queue.
            first: Whether the task goes before the other queued tasks.
        """
        self._update(task.book_id, status=JobStatus.QUEUED, message="")
        with self._condition:
            if first:
                self._queue.appendleft(task)
            else:
                self._queue.append(task)
            self._condition.notify_all()

    def is_busy(self, book_id: str) -> bool:
        """Return whether a task of the book is queued or running."""
        with self._condition:
            running = self._current is not None and self._current.book_id == book_id
            return running or any(task.book_id == book_id for task in self._queue)

    def pause(self, book_id: str) -> None:
        """Pause the tasks of a book; a running task stops after its current batch."""
        self._halt(book_id, _StopReason.PAUSE, JobStatus.PAUSED)

    def cancel(self, book_id: str) -> None:
        """Cancel the tasks of a book; a running task stops after its current batch."""
        self._halt(book_id, _StopReason.CANCEL, JobStatus.CANCELLED)

    def remove(self, book_id: str) -> None:
        """Drop the tasks of a book and wait until a running task has stopped."""
        self._halt(book_id, _StopReason.DELETE, None)
        with self._condition:
            self._condition.wait_for(
                lambda: self._current is None or self._current.book_id != book_id
            )

    def restart(self, book_id: str) -> None:
        """Restart the running task of a book so that it picks up changed settings.

        A queued task reads the book when it starts, so it needs no restart.
        """
        with self._condition:
            if self._current is not None and self._current.book_id == book_id:
                self._request_stop(_StopReason.RESTART)

    def _halt(self, book_id: str, reason: _StopReason, status: JobStatus | None) -> None:
        """Remove queued tasks of a book and ask its running task to stop."""
        with self._condition:
            removed = [task for task in self._queue if task.book_id == book_id]
            for task in removed:
                self._queue.remove(task)
            running = self._current is not None and self._current.book_id == book_id
            if running:
                self._request_stop(reason)
        if status is not None and (removed or not running):
            self._update(book_id, status=status, step=None)

    def _request_stop(self, reason: _StopReason) -> None:
        """Ask the running task to stop; the caller holds the condition lock."""
        if self._current is None:
            return
        self._stop_reason = reason
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()

    def _should_stop(self) -> bool:
        """Return whether the running task was asked to stop."""
        return self._stop_reason is not None

    def _loop(self) -> None:
        """Take tasks from the queue and run them until closed."""
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closing or bool(self._queue))
                if self._closing:
                    return
                task = self._queue.popleft()
                self._current = task
                self._stop_reason = None
            try:
                self._run(task)
            finally:
                with self._condition:
                    reason = self._stop_reason
                    self._current = None
                    self._stop_reason = None
                    self._condition.notify_all()
                if reason == _StopReason.RESTART:
                    self.submit(task, first=True)

    def _run(self, task: Task) -> None:
        """Run one task and record its final status."""
        self._update(task.book_id, status=JobStatus.RUNNING, message="")
        try:
            if task.kind == TaskKind.PIPELINE:
                self._pipeline(task.book_id)
            else:
                self._retranslate(task)
        except (_Stopped, TranslationStopped):
            final = {
                _StopReason.PAUSE: JobStatus.PAUSED,
                _StopReason.CANCEL: JobStatus.CANCELLED,
                _StopReason.RESTART: JobStatus.QUEUED,
                _StopReason.SHUTDOWN: JobStatus.QUEUED,
            }.get(self._stop_reason or _StopReason.PAUSE)
            if final is not None:
                self._update(task.book_id, status=final, step=None)
            return
        except Exception as exc:
            _log.exception("Task %s of book %s failed", task.kind, task.book_id)
            self._update(task.book_id, status=JobStatus.FAILED, message=str(exc))
            return
        self._update(task.book_id, status=JobStatus.DONE, step=None, message="")

    def _book(self, book_id: str) -> Book:
        """Load a book.

        Raises:
            _Stopped: If the book was deleted.
        """
        with self._sessions() as session:
            book = session.get(Book, book_id)
        if book is None:
            raise _Stopped(book_id)
        return book

    def _update(self, book_id: str, **fields: object) -> None:
        """Set fields of a book row if the book still exists."""
        with self._sessions.begin() as session:
            book = session.get(Book, book_id)
            if book is None:
                return
            for name, value in fields.items():
                setattr(book, name, value)
            book.updated_at = now()

    def _start_step(self, book_id: str, step: JobStep, total: int) -> None:
        """Record the start of a pipeline step."""
        self._update(
            book_id, step=step, progress_done=0, progress_total=total, step_started_at=now()
        )

    def _progress(self, book_id: str) -> Callable[[int, int], None]:
        """Return a progress callback that stores the progress of a book."""

        def report(done: int, total: int) -> None:
            self._update(book_id, progress_done=done, progress_total=total)

        return report

    def _pipeline(self, book_id: str) -> None:
        """Extract, translate and render a book, skipping a finished extraction."""
        files = self._layout.book(book_id)
        if not files.source_ir.exists():
            self._extract(book_id, files)
        book = self._book(book_id)
        document = read_source_ir(files.source_ir)
        self._start_step(book_id, JobStep.TRANSLATE, 0)
        with self._translators.open(book) as translator:
            rendered = translator.translate(
                document, progress=self._progress(book_id), should_stop=self._should_stop
            )
        with self._sessions() as session:
            edits = manual_texts(session, book_id)
        rendered = replace_translations(
            rendered, {block_id: manual_translation(text) for block_id, text in edits.items()}
        )
        with self._locks.get(book_id):
            write_render_ir(files.render_ir, rendered)
        self._render(book_id, files)

    def _extract(self, book_id: str, files: BookFiles) -> None:
        """Run extraction in a subprocess that is terminated when the task stops.

        Raises:
            _Stopped: If the task was asked to stop.
            AppError: If extraction exits with an error.
        """
        book = self._book(book_id)
        self._start_step(book_id, JobStep.EXTRACT, book.page_count)
        files.work_dir.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            "-m",
            _EXTRACT_MODULE,
            "extract",
            str(files.source_pdf),
            "--out",
            str(files.work_dir),
        ]
        env = {**os.environ, **self._settings.extraction.env}
        with files.extract_log.open("wb") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
            with self._condition:
                self._process = process
                if self._stop_reason is not None:
                    process.terminate()
            try:
                while True:
                    try:
                        code = process.wait(timeout=_PROCESS_POLL_S)
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                with self._condition:
                    self._process = None
        if self._should_stop():
            files.source_ir.unlink(missing_ok=True)
            raise _Stopped(book_id)
        if code != 0:
            tail = files.extract_log.read_text(encoding="utf-8", errors="replace")
            raise AppError(f"Extraction failed: {tail[-_LOG_TAIL_CHARS:]}")

    def _render(self, book_id: str, files: BookFiles) -> None:
        """Render a book with the default export options and store counts and QA."""
        self._start_step(book_id, JobStep.RENDER, 0)
        with self._locks.get(book_id):
            document = read_render_ir(files.render_ir)
        report = self._exporter.export(document, files, self._exporter.default_options())
        (files.export_dir / QA_FILE_NAME).write_text(
            json.dumps(dataclasses.asdict(report), ensure_ascii=False), encoding="utf-8"
        )
        total = counts(document)
        self._update(
            book_id,
            translated_count=total.translated,
            failed_count=total.failed,
            review_count=total.review,
        )

    def _retranslate(self, task: Task) -> None:
        """Translate selected blocks again, record revisions and render the book."""
        files = self._layout.book(task.book_id)
        book = self._book(task.book_id)
        document = read_source_ir(files.source_ir)
        self._start_step(task.book_id, JobStep.RETRANSLATE, len(task.block_ids))
        with self._translators.open(book) as translator:
            results = translator.translate_blocks(
                document,
                list(task.block_ids),
                use_cache=True,
                progress=self._progress(task.book_id),
                should_stop=self._should_stop,
            )
        apply_retranslations(self._sessions, self._locks, files, task.book_id, results, task.note)
        self._render(task.book_id, files)


def apply_retranslations(
    sessions: sessionmaker[Session],
    locks: BookLocks,
    files: BookFiles,
    book_id: str,
    results: dict[str, BlockTranslation],
    note: str,
) -> None:
    """Write new block translations into the render IR and record revisions.

    Args:
        sessions: Database session factory.
        locks: Render IR locks.
        files: File layout of the book.
        book_id: Book identifier.
        results: New translation per block id.
        note: Revision note.
    """
    with locks.get(book_id):
        document = read_render_ir(files.render_ir)
        previous = {block.id: block.translation.text for block in document.blocks}
        write_render_ir(files.render_ir, replace_translations(document, results))
    total = counts(replace_translations(document, results))
    stamp = now()
    with sessions.begin() as session:
        for block_id, translation in results.items():
            session.add(
                BlockRevision(
                    book_id=book_id,
                    block_id=block_id,
                    kind=RETRANSLATE,
                    previous_text=previous.get(block_id),
                    text=translation.text,
                    note=note,
                    created_at=stamp,
                )
            )
        book = session.get(Book, book_id)
        if book is not None:
            book.translated_count = total.translated
            book.failed_count = total.failed
            book.review_count = total.review
            book.updated_at = stamp
