"""Temporal activity implementations of the translation pipeline."""

import contextvars
import dataclasses
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from typing import Any

import regex
import yaml
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from temporalio import activity
from temporalio.exceptions import CancelledError

from abt_contracts.events import (
    BatchTranslated,
    ExtractionCompleted,
    InferenceCompleted,
    JobCompleted,
    JobFailed,
    RenderCompleted,
    make_event,
)
from abt_contracts.ir.book import BlockType, BookDocument
from abt_contracts.ir.translation import Genre, RenderDocument
from abt_library import keys
from abt_library.errors import AppError
from abt_library.infrastructure import Infrastructure
from abt_library.services.address_check import AddressChecker, apply_flags
from abt_library.services.documents import (
    BookStore,
    manual_texts,
    manual_translation,
    now,
    replace_translations,
)
from abt_library.services.export import ExportService
from abt_library.services.notes import NotesStore
from abt_library.services.preparation import (
    Preparer,
    WebResearcher,
    book_identity,
    book_isbn,
)
from abt_library.services.profiles import profile_key
from abt_library.services.proposals import ProposalStore
from abt_library.services.reextraction import match_blocks, remap_records
from abt_library.services.review import apply_retranslations
from abt_library.services.translation import TranslatorFactory
from abt_library.settings import AppSettings
from abt_orchestration import (
    Activity,
    ApplyInput,
    BatchInput,
    BlockInput,
    ChapterPlan,
    JobRef,
    JobStatus,
    Plan,
    PlanInput,
    RenderInput,
    StatusUpdate,
)
from abt_storage.models import BatchFailure, Book, Job, Render
from abt_storage.outbox import add_events
from abt_translation.batching import Batch, kept_blocks
from abt_translation.prompts import plain_text
from abt_translation.translator import BatchOutcome, RunStats, Translator

_EXTRACT_PACKAGE = "abt_extraction"
_EXTRACT_MODULE = "abt_extraction.cli"
_EXTRACT_CONFIG = "config/inspection.yaml"
_SOURCE_IR_NAME = "source.ir.json"
_EXTRACT_LOG = "extract.log"
_PROCESS_POLL_S = 1.0
_BATCH_WORK = "extract-batches"
_BATCH_GLOB = "pages-*.json"
_LOG_TAIL_CHARS = 600
_NOT_TRANSLATED = "not translated"
_CACHED_RESEARCH = "Dùng kết quả tra cứu web đã lưu"
_FINAL = frozenset({JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED})
_TRANSLATE_PURPOSE = "translate"
_PREPARE_PURPOSE = "prepare"
_ADDRESS_CHECK_PURPOSE = "address_check"

_log = logging.getLogger(__name__)


@contextmanager
def _heartbeating(interval_s: float) -> Iterator[None]:
    """Send activity heartbeats from a background thread while the block runs."""
    stop = threading.Event()
    context = contextvars.copy_context()

    def beat() -> None:
        while not stop.wait(interval_s):
            context.run(activity.heartbeat)

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def _workflow_id() -> str:
    """Return the workflow id of the running activity."""
    return activity.info().workflow_id or ""


def _usage_event(
    job: JobRef, book: Book, purpose: str, requests: int, tokens_in: int, tokens_out: int
) -> list[Any]:
    """Return an ``InferenceCompleted`` event, or nothing when no request was sent."""
    if requests == 0:
        return []
    usage = InferenceCompleted(
        job_id=job.job_id,
        book_id=book.id,
        purpose=purpose,
        profile=book.profile,
        model=book.model,
        requests=requests,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )
    return [make_event(usage, job.job_id, _workflow_id())]


class Activities:
    """Activities bound to the services of one worker process."""

    def __init__(
        self,
        settings: AppSettings,
        infra: Infrastructure,
        books: BookStore,
        translators: TranslatorFactory,
        exporter: ExportService,
        notes: NotesStore,
    ) -> None:
        """Create the activities.

        Args:
            settings: Application settings.
            infra: Backing service clients.
            books: Book store.
            translators: Translator factory.
            exporter: Export service.
            notes: Translation notes store.
        """
        self._settings = settings
        self._infra = infra
        self._books = books
        self._translators = translators
        self._exporter = exporter
        self._notes = notes
        self._proposals = ProposalStore(infra.sessions, books)
        self._work = settings.infrastructure.work_dir
        self._plans: OrderedDict[tuple[str, tuple[str, ...] | None], list[Batch]] = OrderedDict()
        self._plans_lock = threading.Lock()

    def _plan(
        self,
        translator: Translator,
        book: Book,
        document: BookDocument,
        block_ids: list[str] | None,
    ) -> list[Batch]:
        """Return the batches of a book's source document, or of selected blocks.

        Plans are kept per source document and block selection, up to
        ``jobs.source_cache_size`` of them, least recently used first out.

        Args:
            translator: Translator of the book.
            book: Book whose source document is planned.
            document: Source document of the book.
            block_ids: Ids of the selected blocks, or ``None`` for every block.

        Returns:
            Batches in reading order.
        """
        key = (book.source_ir_key or book.id, None if block_ids is None else tuple(block_ids))
        with self._plans_lock:
            batches = self._plans.get(key)
            if batches is not None:
                self._plans.move_to_end(key)
                return batches
        batches = translator.plan(document, block_ids)
        with self._plans_lock:
            self._plans[key] = batches
            self._plans.move_to_end(key)
            while len(self._plans) > self._settings.jobs.source_cache_size:
                self._plans.popitem(last=False)
        return batches

    @activity.defn(name=Activity.SET_STATUS)
    def set_status(self, data: StatusUpdate) -> None:
        """Record the status of a job on its book and job rows."""
        fields: dict[str, object] = {"status": data.status, "message": data.message}
        if data.status in _FINAL:
            fields["step"] = None
        elif data.step is not None:
            fields["step"] = data.step
        elif data.status == JobStatus.PAUSED:
            fields["step"] = None
        if data.total is not None:
            fields |= {"progress_done": 0, "progress_total": data.total, "step_started_at": now()}
        self._books.update(data.job.book_id, events=(), **fields)
        with self._infra.sessions.begin() as session:
            job = session.get(Job, data.job.job_id)
            if job is None:
                return
            job.status = data.status
            job.finished_at = now() if data.status in _FINAL else None
            book = session.get(Book, data.job.book_id)
            title = book.title if book else ""
            if data.status == JobStatus.DONE:
                payload: JobCompleted | JobFailed = JobCompleted(
                    job_id=job.id,
                    kind=job.kind,
                    title=title,
                    failed_blocks=book.failed_count if book else 0,
                )
            elif data.status == JobStatus.FAILED:
                payload = JobFailed(job_id=job.id, kind=job.kind, title=title, message=data.message)
            else:
                return
            add_events(session, [make_event(payload, data.job.book_id, _workflow_id())])

    @activity.defn(name=Activity.EXTRACT)
    def extract(self, job: JobRef) -> None:
        """Extract the source IR of a book in a subprocess and store it.

        Skips books that already have a source IR. The subprocess is terminated when the
        activity is cancelled.

        Raises:
            AppError: If extraction exits with an error.
        """
        book = self._books.get(job.book_id)
        if book.source_ir_key is not None:
            return
        key, document = self._extract_document(book, job)
        self._books.update(
            book.id,
            events=[make_event(self._extracted(job, document), book.id, _workflow_id())],
            source_ir_key=key,
            extractor_version=document.extractor.version,
        )

    @activity.defn(name=Activity.REEXTRACT)
    def reextract(self, job: JobRef) -> None:
        """Extract a book again and move its revisions and memory to the new blocks.

        Old blocks are matched to new blocks by type and text; revisions of unmatched
        blocks are detached. The book keeps its old source IR until the new one and the
        moved records are committed together. Skips a book already extracted by the job.

        Raises:
            AppError: If extraction exits with an error.
        """
        book = self._books.get(job.book_id)
        if book.source_ir_key == keys.source_ir(book.id, job.job_id):
            return
        previous = self._books.source_document(book)
        key, document = self._extract_document(book, job)
        mapping = match_blocks(previous, document)
        with self._infra.sessions.begin() as session:
            outcome = remap_records(session, book.id, mapping)
            row = session.get(Book, book.id)
            if row is None:
                return
            row.source_ir_key = key
            row.extractor_version = document.extractor.version
            row.updated_at = now()
            add_events(
                session, [make_event(self._extracted(job, document), book.id, _workflow_id())]
            )
        self._infra.events.publish(book.id)
        _log.info(
            "Re-extracted %s: %d blocks moved, %d detached",
            book.id,
            outcome.moved_blocks,
            outcome.detached_blocks,
        )

    @staticmethod
    def _extracted(job: JobRef, document: BookDocument) -> ExtractionCompleted:
        """Return the extraction event of a job."""
        return ExtractionCompleted(
            job_id=job.job_id,
            extractor_version=document.extractor.version,
            block_count=len(document.blocks),
        )

    def _extract_document(self, book: Book, job: JobRef) -> tuple[str, BookDocument]:
        """Extract a book's PDF and store the source IR under the job's key.

        Returns:
            Object key and content of the stored source IR.

        Raises:
            AppError: If extraction exits with an error.
        """
        pdf = self._books.source_pdf(book.id)
        batch_dir = self._ensure_work(_BATCH_WORK) / f"{book.id}-{job.job_id}"
        batch_dir.mkdir(exist_ok=True)
        out_dir = Path(tempfile.mkdtemp(dir=self._ensure_work("extract")))
        try:
            self._run_extraction(pdf, out_dir, batch_dir, book)
            document = BookDocument.model_validate_json(
                (out_dir / _SOURCE_IR_NAME).read_text(encoding="utf-8")
            )
            key = keys.source_ir(book.id, job.job_id)
            self._infra.store.put_file(key, out_dir / _SOURCE_IR_NAME, keys.JSON_TYPE)
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)
        shutil.rmtree(batch_dir, ignore_errors=True)
        return key, document

    def _extraction_config(self, out_dir: Path) -> tuple[Path, int]:
        """Write the packaged extraction settings with the configured table VLM URL.

        Returns:
            Path of the written settings file and the pages read per batch.
        """
        packaged = resources.files(_EXTRACT_PACKAGE) / _EXTRACT_CONFIG
        config = yaml.safe_load(packaged.read_text(encoding="utf-8"))
        config["table"]["vlm"]["base_url"] = self._settings.extraction.table_vlm_url
        path = out_dir / Path(_EXTRACT_CONFIG).name
        path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
        return path, int(config["extract"]["batch_pages"])

    def _run_extraction(self, pdf: Path, out_dir: Path, batch_dir: Path, book: Book) -> None:
        """Run the extraction CLI with heartbeats; terminate it when interrupted.

        Finished page batches are kept in ``batch_dir`` and reused by a later attempt;
        the book's progress counts the pages of finished batches.
        """
        config, batch_pages = self._extraction_config(out_dir)
        command = [
            sys.executable,
            "-m",
            _EXTRACT_MODULE,
            "extract",
            str(pdf),
            "--out",
            str(out_dir),
            "--batch-dir",
            str(batch_dir),
            "--config",
            str(config),
        ]
        reported = -1

        def report() -> None:
            nonlocal reported
            done = min(len(list(batch_dir.glob(_BATCH_GLOB))) * batch_pages, book.page_count)
            if done != reported:
                reported = done
                self._books.update(book.id, progress_done=done, progress_total=book.page_count)

        env = {**os.environ, **self._settings.extraction.env}
        log_path = out_dir / _EXTRACT_LOG
        with log_path.open("wb") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
            try:
                while True:
                    try:
                        code = process.wait(timeout=_PROCESS_POLL_S)
                        break
                    except subprocess.TimeoutExpired:
                        if activity.is_cancelled():
                            raise CancelledError("Extraction cancelled") from None
                        activity.heartbeat()
                        report()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
        if code != 0:
            tail = log_path.read_text(encoding="utf-8", errors="replace")
            raise AppError(f"Extraction failed: {tail[-_LOG_TAIL_CHARS:]}")

    @activity.defn(name=Activity.PREPARE_BOOK)
    def prepare_book(self, job: JobRef) -> bool:
        """Write the brief, glossary, forms of address and style guide of a book.

        Skips books prepared earlier.

        Returns:
            Whether the book was prepared by this call.
        """
        book = self._books.get(job.book_id)
        if book.prepared_at is not None:
            return False
        document = self._books.source_document(book)
        settings = self._settings.preparation
        isbn = book_isbn(document, settings.research.isbn_pages)
        identity = book_identity(book.title, book.author, isbn)
        cached = self._notes.cached_brief(identity) if book.web_research else None
        research = None
        if book.web_research and cached is None:
            research = WebResearcher(settings.research).run(book.title, book.author, isbn)
        usage = [0, 0, 0]
        usage_lock = threading.Lock()

        def progress(done: int, total: int) -> None:
            self._books.update(book.id, progress_done=done, progress_total=total)

        with (
            _heartbeating(self._settings.jobs.heartbeat_interval_s),
            self._translators.provider(book) as (translation, provider),
        ):

            def complete(system: str, user: str) -> str:
                result = provider.complete(system, user)
                with usage_lock:
                    usage[0] += 1
                    usage[1] += result.tokens_in
                    usage[2] += result.tokens_out
                return result.text

            preparer = Preparer(
                settings,
                book.source_lang,
                translation.target_lang,
                self._translators.concurrency(book),
                translation.term_suffixes.get(book.source_lang, ""),
            )
            kept = kept_blocks(
                document.blocks,
                regex.compile(translation.untranslated_sections, regex.IGNORECASE),
            )
            result = preparer.run(
                complete,
                document,
                book.title,
                book.author,
                Genre(book.genre),
                research,
                cached,
                self._notes.manual_terms(book.id),
                kept,
                progress,
            )
        if research is not None and research.pages and result.brief.summary:
            self._notes.store_brief(identity, result.brief)
        if cached is not None:
            result.research_message = _CACHED_RESEARCH
        self._notes.save_preparation(book.id, result)
        with self._infra.sessions.begin() as session:
            session.execute(
                update(Job)
                .where(Job.id == job.job_id)
                .values(
                    requests=Job.requests + usage[0],
                    tokens_in=Job.tokens_in + usage[1],
                    tokens_out=Job.tokens_out + usage[2],
                )
            )
            add_events(session, _usage_event(job, book, _PREPARE_PURPOSE, *usage))
        self._books.update(book.id, prepared_at=now())
        return True

    @activity.defn(name=Activity.PLAN_TRANSLATION)
    def plan_translation(self, data: PlanInput) -> Plan:
        """Return the number of batches and items of a job."""
        book = self._books.get(data.job.book_id)
        document = self._books.source_document(book)
        with self._translators.open(book) as translator:
            batches = self._plan(translator, book, document, data.block_ids)
        item_count = sum(len(batch.items) for batch in batches)
        if data.block_ids is not None:
            return Plan(batch_count=len(batches), item_count=item_count)
        titles = [
            plain_text(block.text) for block in document.blocks if block.type == BlockType.CHAPTER
        ]
        chapters: list[ChapterPlan] = []
        for index, batch in enumerate(batches):
            if chapters and chapters[-1].number == batch.chapter:
                last = chapters[-1]
                chapters[-1] = dataclasses.replace(last, batch_count=last.batch_count + 1)
                continue
            title = titles[batch.chapter - 1] if batch.chapter else ""
            chapters.append(
                ChapterPlan(number=batch.chapter, title=title, first_batch=index, batch_count=1)
            )
        return Plan(
            batch_count=len(batches),
            item_count=item_count,
            chapters=chapters,
            chapter_count=len(titles),
        )

    @activity.defn(name=Activity.TRANSLATE_BATCH)
    def translate_batch(self, data: BatchInput) -> None:
        """Translate one planned batch, store failures and advance the book's progress."""
        book = self._books.get(data.job.book_id)
        document = self._books.source_document(book)
        with (
            _heartbeating(self._settings.jobs.heartbeat_interval_s),
            self._translators.open(book) as translator,
        ):
            batch = self._plan(translator, book, document, data.block_ids)[data.index]
            outcome = translator.translate_batch(batch, use_cache=True)
            stats = translator.stats
        with self._infra.sessions.begin() as session:
            if outcome.texts:
                session.execute(
                    delete(BatchFailure).where(
                        BatchFailure.job_id == data.job.job_id,
                        BatchFailure.item_id.in_(list(outcome.texts)),
                    )
                )
            for item_id, error in outcome.errors.items():
                session.execute(
                    insert(BatchFailure)
                    .values(job_id=data.job.job_id, item_id=item_id, error=error)
                    .on_conflict_do_update(
                        index_elements=[BatchFailure.job_id, BatchFailure.item_id],
                        set_={"error": error},
                    )
                )
            session.execute(
                update(Book)
                .where(Book.id == book.id)
                .values(
                    progress_done=func.least(
                        Book.progress_done + len(batch.items), Book.progress_total
                    ),
                    updated_at=now(),
                )
            )
            session.execute(
                update(Job)
                .where(Job.id == data.job.job_id)
                .values(
                    requests=Job.requests + stats.requests,
                    tokens_in=Job.tokens_in + stats.tokens_in,
                    tokens_out=Job.tokens_out + stats.tokens_out,
                )
            )
            translated = BatchTranslated(
                job_id=data.job.job_id,
                batch_index=data.index,
                item_ids=sorted(outcome.texts),
                failed_ids=sorted(outcome.errors),
            )
            add_events(
                session,
                [
                    make_event(translated, book.id, _workflow_id()),
                    *self._stats_event(data.job, book, stats),
                ],
            )
        self._infra.events.publish(book.id)

    def _stats_event(self, job: JobRef, book: Book, stats: RunStats) -> list[Any]:
        """Return the usage event of a translator's requests."""
        return _usage_event(
            job, book, _TRANSLATE_PURPOSE, stats.requests, stats.tokens_in, stats.tokens_out
        )

    def _outcome(
        self,
        translator: Translator,
        book: Book,
        document: BookDocument,
        job_id: str,
        block_ids: list[str] | None,
    ) -> BatchOutcome:
        """Collect cached translations and stored failures of every planned item."""
        with self._infra.sessions() as session:
            failures = {
                row.item_id: row.error
                for row in session.scalars(
                    select(BatchFailure).where(BatchFailure.job_id == job_id)
                )
            }
        outcome = BatchOutcome()
        for batch in self._plan(translator, book, document, block_ids):
            cached = translator.cached_outcome(batch)
            outcome.texts.update(cached.texts)
            for item in batch.items:
                if item.id not in cached.texts:
                    outcome.errors[item.id] = failures.get(item.id, _NOT_TRANSLATED)
        return outcome

    @activity.defn(name=Activity.ASSEMBLE_TRANSLATION)
    def assemble_translation(self, job: JobRef) -> None:
        """Build the render IR of a book from the cache and keep its manual edits."""
        book = self._books.get(job.book_id)
        document = self._books.source_document(book)
        with self._translators.open(book) as translator:
            rendered = translator.render_document(
                document, self._outcome(translator, book, document, job.job_id, None)
            )
        with self._infra.sessions() as session:
            edits = manual_texts(session, book.id)
        rendered = replace_translations(
            rendered, {block_id: manual_translation(text) for block_id, text in edits.items()}
        )

        def replace(_current: RenderDocument | None) -> RenderDocument:
            return rendered

        self._books.write_render(book.id, replace, [])

    @activity.defn(name=Activity.CHECK_ADDRESS)
    def check_address(self, job: JobRef) -> int:
        """Mark translated dialogue that contradicts the book's forms of address.

        Books of genres outside ``address_check.genres``, of profiles outside
        ``address_check.profiles``, without forms of address or without a render IR
        are left as they are.

        Returns:
            Number of flagged blocks.
        """
        book = self._books.get(job.book_id)
        settings = self._settings.address_check
        notes = self._notes.book_notes(book.id)
        if book.genre not in settings.genres or profile_key(book.profile) not in settings.profiles:
            return 0
        if notes is None or not notes.address:
            return 0
        if book.render_ir_key is None:
            return 0
        checked = self._books.render_document(book)
        usage = [0, 0, 0]
        with (
            _heartbeating(self._settings.jobs.heartbeat_interval_s),
            self._translators.provider(book) as (_translation, provider),
        ):

            def complete(system: str, user: str) -> str:
                result = provider.complete(system, user)
                usage[0] += 1
                usage[1] += result.tokens_in
                usage[2] += result.tokens_out
                return result.text

            checker = AddressChecker(settings, self._settings.preparation.dialogue_marks)
            flags = checker.check(complete, checked, notes.address)

        def update_render(current: RenderDocument | None) -> RenderDocument:
            return apply_flags(current or checked, checked, flags)

        self._books.write_render(book.id, update_render, [])
        with self._infra.sessions.begin() as session:
            session.execute(
                update(Job)
                .where(Job.id == job.job_id)
                .values(
                    requests=Job.requests + usage[0],
                    tokens_in=Job.tokens_in + usage[1],
                    tokens_out=Job.tokens_out + usage[2],
                )
            )
            add_events(session, _usage_event(job, book, _ADDRESS_CHECK_PURPOSE, *usage))
        _log.info(
            "Address check flagged %d block(s) of book %s; %d truncated request(s) ignored",
            len(flags),
            book.id,
            checker.skipped,
        )
        return len(flags)

    @activity.defn(name=Activity.APPLY_REVISION)
    def apply_revision(self, data: ApplyInput) -> None:
        """Write the translations of a revision's blocks into the render IR."""
        book = self._books.get(data.job.book_id)
        document = self._books.source_document(book)
        with self._translators.open(book) as translator:
            outcome = self._outcome(translator, book, document, data.job.job_id, data.block_ids)
            results = translator.block_translations(document, data.block_ids, outcome)
        apply_retranslations(self._books, book.id, results, data.note, _workflow_id())

    @activity.defn(name=Activity.PROPOSE_REVISION)
    def propose_revision(self, data: ApplyInput) -> None:
        """Store the translations of a revision's blocks as proposals."""
        book = self._books.get(data.job.book_id)
        document = self._books.source_document(book)
        with self._translators.open(book) as translator:
            outcome = self._outcome(translator, book, document, data.job.job_id, data.block_ids)
            results = translator.block_translations(document, data.block_ids, outcome)
        self._proposals.store(book.id, self._books.render_document(book), results, data.note)

    @activity.defn(name=Activity.RETRANSLATE_BLOCK)
    def retranslate_block(self, data: BlockInput) -> None:
        """Translate one block again without the cache and write it into the render IR."""
        book = self._books.get(data.job.book_id)
        document = self._books.source_document(book)
        with (
            _heartbeating(self._settings.jobs.heartbeat_interval_s),
            self._translators.open(book) as translator,
        ):
            results = translator.translate_blocks(document, [data.block_id], use_cache=False)
            stats = translator.stats
        apply_retranslations(self._books, book.id, results, data.note, _workflow_id())
        with self._infra.sessions.begin() as session:
            add_events(session, self._stats_event(data.job, book, stats))

    @activity.defn(name=Activity.RENDER)
    def render(self, data: RenderInput) -> None:
        """Render the current translation of a book and store the outputs and QA report.

        A missing render record is created with the default export options.
        """
        book = self._books.get(data.job.book_id)
        if book.render_ir_key is None:
            raise AppError(f"Book {book.id} has no translation to render")
        with self._infra.sessions.begin() as session:
            record = session.get(Render, data.render_id)
            if record is None:
                record = Render(
                    id=data.render_id,
                    book_id=book.id,
                    options=dataclasses.asdict(self._exporter.default_options()),
                    render_ir_key=book.render_ir_key,
                    qa_report=None,
                    created_at=now(),
                )
                session.add(record)
            else:
                record.render_ir_key = book.render_ir_key
            options = self._exporter.options(record.options)
        document = self._books.render_document(book)
        out_dir = Path(tempfile.mkdtemp(dir=self._ensure_work("render")))
        try:
            with _heartbeating(self._settings.jobs.heartbeat_interval_s):
                outputs, report = self._exporter.export(
                    document, self._books.source_pdf(book.id), out_dir, options
                )
            for path, content_type in (
                (outputs.book_pdf, keys.SOURCE_PDF_TYPE),
                (outputs.book_html, keys.HTML_TYPE),
                (outputs.review_html, keys.HTML_TYPE),
            ):
                self._infra.store.put_file(
                    keys.render_output(book.id, data.render_id, path.name), path, content_type
                )
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)
        with self._infra.sessions.begin() as session:
            record = session.get(Render, data.render_id)
            if record is not None:
                record.qa_report = dataclasses.asdict(report)
        rendered = RenderCompleted(
            job_id=data.job.job_id,
            render_id=data.render_id,
            warning_count=len(report.missing_glyphs)
            + len(report.blank_pages)
            + len(report.overflow_pages)
            + len(report.stranded_heading_pages),
        )
        self._books.update(
            book.id,
            events=[make_event(rendered, book.id, _workflow_id())],
            render_id=data.render_id,
        )

    def _ensure_work(self, name: str) -> Path:
        """Return a subdirectory of the work directory, creating it."""
        path = self._work / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def for_queue(self, queue: str) -> list[Callable[..., Any]]:
        """Return the activity methods served on a task queue."""
        by_queue: dict[str, list[Callable[..., Any]]] = {
            "cpu": [self.extract, self.reextract, self.render],
            "gpu": [
                self.prepare_book,
                self.translate_batch,
                self.retranslate_block,
                self.check_address,
            ],
            "io": [
                self.set_status,
                self.prepare_book,
                self.plan_translation,
                self.translate_batch,
                self.assemble_translation,
                self.check_address,
                self.apply_revision,
                self.propose_revision,
                self.retranslate_block,
            ],
        }
        return by_queue[queue]
