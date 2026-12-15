"""Temporal workflows of the translation pipeline."""

import asyncio
import dataclasses
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError, CancelledError

from abt_orchestration import (
    Activity,
    ApplyInput,
    BatchInput,
    BlockInput,
    BookJobInput,
    ChapterPlan,
    JobOptions,
    JobRef,
    JobStatus,
    JobStep,
    Plan,
    PlanInput,
    RenderInput,
    RevisionInput,
    StatusUpdate,
    TaskQueue,
    queue_for,
)

REVIEW_MESSAGE = "Chờ duyệt ghi chú dịch"
CHAPTER_MESSAGE = "Chương {number}/{count}: {title}"
PREPARATION_PATCH = "book-preparation"
CHAPTERS_PATCH = "chapter-progress"
ADDRESS_CHECK_PATCH = "address-check"
ADDRESS_CHECK_MESSAGE = "Kiểm tra xưng hô"

_NON_RETRYABLE = [
    "TranslationError",
    "SourceIrError",
    "RenderInputError",
    "AppError",
    "AppConfigError",
    "InvalidRequestError",
    "NotFoundError",
    "ConflictError",
]


def _retry(options: JobOptions) -> RetryPolicy:
    """Return the activity retry policy of a run."""
    retry = options.retry
    return RetryPolicy(
        initial_interval=timedelta(seconds=retry.initial_interval_s),
        backoff_coefficient=retry.backoff,
        maximum_interval=timedelta(seconds=retry.max_interval_s),
        maximum_attempts=retry.max_attempts,
        non_retryable_error_types=_NON_RETRYABLE,
    )


def _error_message(error: BaseException) -> str:
    """Return the innermost message of an activity failure chain."""
    current: BaseException | None = error
    message = str(error)
    while current is not None:
        if str(current):
            message = str(current)
        current = current.__cause__
    return message


class _Pipeline:
    """Activity calls shared by the workflows."""

    def __init__(self, job: JobRef, options: JobOptions) -> None:
        """Bind the calls to a job and its options."""
        self.job = job
        self.options = options

    async def call(
        self,
        name: Activity,
        argument: Any,
        queue: TaskQueue,
        timeout_s: float,
        heartbeat: bool = False,
        result_type: type | None = None,
    ) -> Any:
        """Execute an activity and return its result."""
        return await workflow.execute_activity(
            name,
            argument,
            task_queue=queue,
            start_to_close_timeout=timedelta(seconds=timeout_s),
            heartbeat_timeout=(
                timedelta(seconds=self.options.heartbeat_timeout_s) if heartbeat else None
            ),
            retry_policy=_retry(self.options),
            result_type=result_type,
        )

    async def status(
        self,
        status: JobStatus,
        step: JobStep | None = None,
        total: int | None = None,
        message: str = "",
    ) -> None:
        """Record the job status of the book."""
        await self.call(
            Activity.SET_STATUS,
            StatusUpdate(job=self.job, status=status, step=step, total=total, message=message),
            TaskQueue.IO,
            self.options.short_timeout_s,
        )

    async def render(self, render_id: str) -> None:
        """Render the current translation into a render record."""
        await self.call(
            Activity.RENDER,
            RenderInput(job=self.job, render_id=render_id, options=self.options),
            TaskQueue.CPU,
            self.options.render_timeout_s,
            heartbeat=True,
        )

    async def plan(self, block_ids: list[str] | None) -> Plan:
        """Plan the translation batches of the job."""
        return await self.call(
            Activity.PLAN_TRANSLATION,
            PlanInput(job=self.job, block_ids=block_ids),
            TaskQueue.IO,
            self.options.short_timeout_s,
            result_type=Plan,
        )

    def start_batch(
        self, index: int, profile: str, block_ids: list[str] | None
    ) -> workflow.ActivityHandle[Any]:
        """Start one translation batch on the queue of a profile."""
        return workflow.start_activity(
            Activity.TRANSLATE_BATCH,
            BatchInput(job=self.job, index=index, block_ids=block_ids),
            task_queue=queue_for(profile),
            start_to_close_timeout=timedelta(seconds=self.options.batch_timeout_s),
            heartbeat_timeout=timedelta(seconds=self.options.heartbeat_timeout_s),
            retry_policy=_retry(self.options),
        )

    async def finish_failed(self, error: BaseException) -> None:
        """Record a failed job and raise a non-retryable workflow failure."""
        message = _error_message(error)
        await self.status(JobStatus.FAILED, message=message)
        raise ApplicationError(message, non_retryable=True) from error


@workflow.defn
class BookJobWorkflow:
    """Extract, translate and render a book; supports pause, resume and model changes."""

    def __init__(self) -> None:
        """Start unpaused."""
        self._paused = False
        self._profile = ""
        self._message = ""

    @workflow.signal
    def pause(self) -> None:
        """Stop starting new work until ``resume``; running batches finish."""
        self._paused = True

    @workflow.signal
    def resume(self) -> None:
        """Continue after ``pause``."""
        self._paused = False

    @workflow.signal
    def set_profile(self, profile: str) -> None:
        """Send the batches not yet started to the queue of another profile."""
        self._profile = profile

    @workflow.run
    async def run(self, data: BookJobInput) -> None:
        """Run the pipeline of one book."""
        self._profile = data.profile
        self._paused = self._paused or data.paused
        pipeline = _Pipeline(data.job, data.options)
        try:
            if data.resume_batch == 0:
                await self._extract(pipeline, data.reextract)
                if workflow.patched(PREPARATION_PATCH):
                    await self._prepare(pipeline, data.review_notes)
            await self._translate(pipeline, data)
            if workflow.patched(ADDRESS_CHECK_PATCH):
                await self._check_address(pipeline)
            self._message = ""
            await self._wait_unpaused(pipeline, JobStep.RENDER)
            await pipeline.status(JobStatus.RUNNING, JobStep.RENDER, total=0)
            await pipeline.render(workflow.uuid4().hex)
            await pipeline.status(JobStatus.DONE)
        except asyncio.CancelledError:
            await pipeline.status(JobStatus.CANCELLED)
            raise
        except ActivityError as error:
            if isinstance(error.cause, CancelledError):
                await pipeline.status(JobStatus.CANCELLED)
                raise
            await pipeline.finish_failed(error)

    async def _wait_unpaused(self, pipeline: _Pipeline, step: JobStep) -> None:
        """Wait for ``resume`` when paused, recording the paused status meanwhile."""
        if not self._paused:
            return
        await pipeline.status(JobStatus.PAUSED)
        await workflow.wait_condition(lambda: not self._paused)
        await pipeline.status(JobStatus.RUNNING, step, message=self._message)

    async def _extract(self, pipeline: _Pipeline, again: bool) -> None:
        """Run extraction, cancelling and restarting it around a pause.

        Args:
            pipeline: Activity calls of the run.
            again: Whether the book is extracted again with ``reextract``.
        """
        while True:
            await self._wait_unpaused(pipeline, JobStep.EXTRACT)
            await pipeline.status(JobStatus.RUNNING, JobStep.EXTRACT, total=0)
            handle = workflow.start_activity(
                Activity.REEXTRACT if again else Activity.EXTRACT,
                pipeline.job,
                task_queue=TaskQueue.CPU,
                start_to_close_timeout=timedelta(seconds=pipeline.options.extract_timeout_s),
                heartbeat_timeout=timedelta(seconds=pipeline.options.heartbeat_timeout_s),
                retry_policy=_retry(pipeline.options),
                cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
            )
            await workflow.wait_condition(lambda h=handle: h.done() or self._paused)
            if handle.done():
                await handle
                return
            handle.cancel()
            try:
                await handle
                return
            except ActivityError as error:
                if not isinstance(error.cause, CancelledError):
                    raise

    async def _prepare(self, pipeline: _Pipeline, review: bool) -> None:
        """Prepare the book notes, then pause for the user when review is requested."""
        await self._wait_unpaused(pipeline, JobStep.PREPARE)
        await pipeline.status(JobStatus.RUNNING, JobStep.PREPARE, total=0)
        prepared = await pipeline.call(
            Activity.PREPARE_BOOK,
            pipeline.job,
            queue_for(self._profile),
            pipeline.options.prepare_timeout_s,
            heartbeat=True,
            result_type=bool,
        )
        if prepared and review:
            self._paused = True
            await pipeline.status(JobStatus.PAUSED, JobStep.PREPARE, message=REVIEW_MESSAGE)
            await workflow.wait_condition(lambda: not self._paused)

    async def _check_address(self, pipeline: _Pipeline) -> None:
        """Mark translated dialogue that contradicts the book's forms of address."""
        self._message = ADDRESS_CHECK_MESSAGE
        await self._wait_unpaused(pipeline, JobStep.TRANSLATE)
        await pipeline.status(JobStatus.RUNNING, JobStep.TRANSLATE, message=self._message)
        await pipeline.call(
            Activity.CHECK_ADDRESS,
            pipeline.job,
            queue_for(self._profile),
            pipeline.options.prepare_timeout_s,
            heartbeat=True,
            result_type=int,
        )

    async def _enter_chapter(self, pipeline: _Pipeline, chapter: ChapterPlan, count: int) -> None:
        """Record the chapter being translated in the job status message."""
        self._message = (
            CHAPTER_MESSAGE.format(number=chapter.number, count=count, title=chapter.title)
            if chapter.number
            else ""
        )
        await pipeline.status(JobStatus.RUNNING, JobStep.TRANSLATE, message=self._message)

    async def _translate(self, pipeline: _Pipeline, data: BookJobInput) -> None:
        """Translate every batch with bounded concurrency, honouring pause.

        Chapters are started in order and named in the status message. At a chapter
        start, when Temporal suggests it, the run waits for its running batches and
        continues as new from that chapter.
        """
        plan = await pipeline.plan(None)
        start = data.resume_batch
        if start == 0:
            await pipeline.status(JobStatus.RUNNING, JobStep.TRANSLATE, total=plan.item_count)
        chaptered = workflow.patched(CHAPTERS_PATCH)
        chapters = {chapter.first_batch: chapter for chapter in plan.chapters} if chaptered else {}
        if chaptered and plan.chapter_count:
            current = [chapter for chapter in plan.chapters if chapter.first_batch <= start]
            if current:
                await self._enter_chapter(pipeline, current[-1], plan.chapter_count)
        pending: set[workflow.ActivityHandle[Any]] = set()
        next_index = start
        while next_index < plan.batch_count or pending:
            limit = pipeline.options.batch_concurrency[self._profile]
            while not self._paused and next_index < plan.batch_count and len(pending) < limit:
                chapter = chapters.get(next_index)
                if chapter is not None and next_index > start:
                    if workflow.info().is_continue_as_new_suggested():
                        if pending:
                            break
                        workflow.continue_as_new(
                            dataclasses.replace(
                                data,
                                profile=self._profile,
                                resume_batch=next_index,
                                paused=self._paused,
                            )
                        )
                    if plan.chapter_count:
                        await self._enter_chapter(pipeline, chapter, plan.chapter_count)
                pending.add(pipeline.start_batch(next_index, self._profile, None))
                next_index += 1
            if not pending:
                await self._wait_unpaused(pipeline, JobStep.TRANSLATE)
                continue
            done, rest = await workflow.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            pending = set(rest)
            for handle in done:
                await handle
        await pipeline.call(
            Activity.ASSEMBLE_TRANSLATION,
            pipeline.job,
            TaskQueue.IO,
            pipeline.options.short_timeout_s,
        )


@workflow.defn
class RevisionWorkflow:
    """Translate selected blocks again, write them into the render IR and render."""

    @workflow.run
    async def run(self, data: RevisionInput) -> None:
        """Run one revision."""
        pipeline = _Pipeline(data.job, data.options)
        try:
            plan = await pipeline.plan(data.block_ids)
            await pipeline.status(JobStatus.RUNNING, JobStep.RETRANSLATE, total=plan.item_count)
            limit = data.options.batch_concurrency[data.profile]
            pending: set[workflow.ActivityHandle[Any]] = set()
            for index in range(plan.batch_count):
                if len(pending) >= limit:
                    done, rest = await workflow.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                    pending = set(rest)
                    for handle in done:
                        await handle
                pending.add(pipeline.start_batch(index, data.profile, data.block_ids))
            for handle in pending:
                await handle
            if data.propose:
                await pipeline.call(
                    Activity.PROPOSE_REVISION,
                    ApplyInput(job=data.job, block_ids=data.block_ids, note=data.note),
                    TaskQueue.IO,
                    data.options.short_timeout_s,
                )
                await pipeline.status(JobStatus.DONE)
                return
            await pipeline.call(
                Activity.APPLY_REVISION,
                ApplyInput(job=data.job, block_ids=data.block_ids, note=data.note),
                TaskQueue.IO,
                data.options.short_timeout_s,
            )
            await pipeline.status(JobStatus.RUNNING, JobStep.RENDER, total=0)
            await pipeline.render(workflow.uuid4().hex)
            await pipeline.status(JobStatus.DONE)
        except asyncio.CancelledError:
            await pipeline.status(JobStatus.CANCELLED)
            raise
        except ActivityError as error:
            if isinstance(error.cause, CancelledError):
                await pipeline.status(JobStatus.CANCELLED)
                raise
            await pipeline.finish_failed(error)


@workflow.defn
class RetranslateBlockWorkflow:
    """Translate one block again without the cache and write it into the render IR."""

    @workflow.run
    async def run(self, data: BlockInput) -> None:
        """Run the retranslation."""
        await _Pipeline(data.job, data.options).call(
            Activity.RETRANSLATE_BLOCK,
            data,
            queue_for(data.profile),
            data.options.batch_timeout_s,
            heartbeat=True,
        )


@workflow.defn
class RenderWorkflow:
    """Render the current translation of a book with chosen layout options."""

    @workflow.run
    async def run(self, data: RenderInput) -> None:
        """Run the render."""
        await _Pipeline(data.job, data.options).render(data.render_id)


WORKFLOWS = [BookJobWorkflow, RevisionWorkflow, RetranslateBlockWorkflow, RenderWorkflow]
