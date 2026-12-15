"""Temporal task queues, job states, workflow inputs and activity names."""

from dataclasses import dataclass, field
from enum import StrEnum


class TaskQueue(StrEnum):
    """Temporal task queues."""

    CPU = "cpu"
    GPU = "gpu"
    IO = "io"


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
    PREPARE = "prepare"
    TRANSLATE = "translate"
    RENDER = "render"
    RETRANSLATE = "retranslate"


class JobKind(StrEnum):
    """Kind of workflow run recorded in the ``jobs`` table."""

    BOOK = "book"
    REVISION = "revision"
    BLOCK = "block"
    RENDER = "render"


class Activity(StrEnum):
    """Names of the activities implemented by the workers."""

    SET_STATUS = "set_status"
    EXTRACT = "extract"
    REEXTRACT = "reextract"
    PREPARE_BOOK = "prepare_book"
    PLAN_TRANSLATION = "plan_translation"
    TRANSLATE_BATCH = "translate_batch"
    ASSEMBLE_TRANSLATION = "assemble_translation"
    CHECK_ADDRESS = "check_address"
    APPLY_REVISION = "apply_revision"
    PROPOSE_REVISION = "propose_revision"
    RETRANSLATE_BLOCK = "retranslate_block"
    RENDER = "render"


LOCAL_PROFILE = "local"
WORKFLOW_QUEUE = TaskQueue.IO


@dataclass(frozen=True)
class RetryOptions:
    """Retry policy of activities.

    Attributes:
        initial_interval_s: Delay before the first retry.
        backoff: Multiplier of the delay after each retry.
        max_interval_s: Largest delay between retries.
        max_attempts: Attempts including the first one.
    """

    initial_interval_s: float
    backoff: float
    max_interval_s: float
    max_attempts: int


@dataclass(frozen=True)
class JobOptions:
    """Timeouts and limits of a workflow run, fixed when the run starts.

    Attributes:
        batch_concurrency: Translation batches running at once per profile kind; the
            local value is the one of the local runtime selected when the run starts.
        extract_timeout_s: Longest extraction activity.
        batch_timeout_s: Longest translation batch activity.
        render_timeout_s: Longest render activity.
        short_timeout_s: Longest bookkeeping activity.
        heartbeat_timeout_s: Time without heartbeat after which an activity is retried.
        retry: Retry policy of activities.
        prepare_timeout_s: Longest preparation activity; 0 in inputs of runs started
            before preparation existed.
    """

    batch_concurrency: dict[str, int]
    extract_timeout_s: float
    batch_timeout_s: float
    render_timeout_s: float
    short_timeout_s: float
    heartbeat_timeout_s: float
    retry: RetryOptions
    prepare_timeout_s: float = 0.0


@dataclass(frozen=True)
class JobRef:
    """Book and job a workflow or activity works on.

    Attributes:
        book_id: Book identifier.
        job_id: Job identifier.
    """

    book_id: str
    job_id: str


@dataclass(frozen=True)
class BookJobInput:
    """Input of ``BookJobWorkflow``.

    Attributes:
        job: Book and job.
        profile: Model profile key at start.
        options: Timeouts and limits.
        review_notes: Whether the run pauses for the user after a new preparation;
            ``False`` in inputs of runs started before preparation existed.
        resume_batch: Index of the first batch to translate in a run continued as new;
            0 starts the pipeline from extraction.
        paused: Whether a run continued as new starts paused.
        reextract: Whether the run extracts the book again, moving its edits to the
            new blocks.
    """

    job: JobRef
    profile: str
    options: JobOptions
    review_notes: bool = False
    resume_batch: int = 0
    paused: bool = False
    reextract: bool = False


@dataclass(frozen=True)
class RevisionInput:
    """Input of ``RevisionWorkflow``.

    Attributes:
        job: Book and job.
        profile: Model profile key.
        block_ids: Blocks to translate again.
        note: Revision note recorded with each changed block.
        options: Timeouts and limits.
        propose: Whether the new translations are stored as proposals for the user to
            accept or reject instead of being written into the render IR and rendered.
    """

    job: JobRef
    profile: str
    block_ids: list[str]
    note: str
    options: JobOptions
    propose: bool = False


@dataclass(frozen=True)
class BlockInput:
    """Input of ``RetranslateBlockWorkflow`` and of the ``retranslate_block`` activity.

    Attributes:
        job: Book and job.
        profile: Model profile key.
        block_id: Block to translate again without the cache.
        note: Revision note.
        options: Timeouts and limits.
    """

    job: JobRef
    profile: str
    block_id: str
    note: str
    options: JobOptions


@dataclass(frozen=True)
class RenderInput:
    """Input of ``RenderWorkflow`` and of the ``render`` activity.

    Attributes:
        job: Book and job.
        render_id: Render record to fill.
        options: Timeouts and limits.
    """

    job: JobRef
    render_id: str
    options: JobOptions


@dataclass(frozen=True)
class StatusUpdate:
    """Input of the ``set_status`` activity.

    Attributes:
        job: Book and job.
        status: New job status.
        step: Current step, or ``None`` when no step runs.
        total: Total units of a new step; ``None`` keeps the progress unchanged.
        message: Status or error message.
    """

    job: JobRef
    status: JobStatus
    step: JobStep | None = None
    total: int | None = None
    message: str = ""


@dataclass(frozen=True)
class PlanInput:
    """Input of the ``plan_translation`` activity.

    Attributes:
        job: Book and job.
        block_ids: Blocks to plan, or ``None`` for every block.
    """

    job: JobRef
    block_ids: list[str] | None = None


@dataclass(frozen=True)
class ChapterPlan:
    """Consecutive batches of one chapter.

    Attributes:
        number: 1-based chapter number; 0 for text before the first chapter.
        title: Plain source text of the chapter heading; empty for number 0.
        first_batch: Index of the chapter's first batch.
        batch_count: Number of batches of the chapter.
    """

    number: int
    title: str
    first_batch: int
    batch_count: int


@dataclass(frozen=True)
class Plan:
    """Translation plan of a job.

    Attributes:
        batch_count: Number of batches.
        item_count: Number of items in all batches.
        chapters: Chapters in batch order; empty in plans of selected blocks.
        chapter_count: Number of chapter headings in the book.
    """

    batch_count: int
    item_count: int
    chapters: list[ChapterPlan] = field(default_factory=list)
    chapter_count: int = 0


@dataclass(frozen=True)
class BatchInput:
    """Input of the ``translate_batch`` activity.

    Attributes:
        job: Book and job.
        index: Zero-based batch index in the plan.
        block_ids: Planned blocks, or ``None`` for every block.
    """

    job: JobRef
    index: int
    block_ids: list[str] | None = None


@dataclass(frozen=True)
class ApplyInput:
    """Input of the ``apply_revision`` and ``propose_revision`` activities.

    Attributes:
        job: Book and job.
        block_ids: Translated blocks to write into the render IR.
        note: Revision note.
    """

    job: JobRef
    block_ids: list[str] = field(default_factory=list)
    note: str = ""


def queue_for(profile: str) -> TaskQueue:
    """Return the task queue of model calls for a profile key."""
    return TaskQueue.GPU if profile == LOCAL_PROFILE else TaskQueue.IO


def workflow_id(kind: JobKind, job_id: str) -> str:
    """Return the Temporal workflow id of a job."""
    return f"{kind}-{job_id}"
