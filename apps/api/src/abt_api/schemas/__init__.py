"""API-local request and response models."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

ProfileKey = Literal["local", "cloud"]


class UploadOut(BaseModel):
    """Facts about an uploaded PDF."""

    upload_id: str
    file_name: str
    size_bytes: int
    page_count: int
    has_text_layer: bool
    title: str
    author: str
    detected_lang: str | None


class BookCreate(BaseModel):
    """Request to create a book from an upload and start its job."""

    upload_id: str
    title: str
    author: str
    genre: Literal["technical", "literary"]
    source_lang: str
    profile: ProfileKey
    model: str
    web_research: bool
    review_glossary: bool


class BookUpdate(BaseModel):
    """Request to change a book's model; a running job restarts with the new model."""

    profile: ProfileKey
    model: str


class BookOut(BaseModel):
    """Book with the state of its job."""

    id: str
    title: str
    author: str
    file_name: str
    page_count: int
    genre: str
    source_lang: str
    profile: str
    profile_label: str
    model: str
    status: str
    step: str | None
    progress_done: int
    progress_total: int
    eta_s: int | None
    message: str
    translated_count: int
    failed_count: int
    review_count: int
    has_translation: bool
    has_output: bool
    web_research: bool
    review_glossary: bool
    prepared: bool
    created_at: datetime
    updated_at: datetime


class LanguageOut(BaseModel):
    """Offered source language."""

    name: str
    label: str


class ModelChoice(BaseModel):
    """Model offered when adding a book."""

    profile: ProfileKey
    label: str
    model: str


class OptionsOut(BaseModel):
    """Choices of the Add book dialog."""

    languages: list[LanguageOut]
    default_language: str
    models: list[ModelChoice]
    default_profile: ProfileKey


class MarkOut(BaseModel):
    """Inline mark of a block."""

    kind: str
    label: str | None = None
    href: str | None = None


class CellOut(BaseModel):
    """Source table cell."""

    text: str
    header: bool
    row_span: int
    col_span: int


class BoxOut(BaseModel):
    """Block region on a source page."""

    page: int
    bbox: tuple[float, float, float, float]


class BlockOut(BaseModel):
    """Source and translation of a block."""

    id: str
    type: str
    boxes: list[BoxOut]
    source: str
    source_cells: list[list[CellOut]] | None
    marks: dict[str, MarkOut]
    footnote_label: str | None
    status: str
    translation: str | None
    cells: list[list[str]] | None
    review: list[str]
    error: str | None
    manual: bool
    row_with_previous: bool
    math: dict[str, str]


class DocumentOut(BaseModel):
    """Blocks of a translated book."""

    book: BookOut
    page_count: int
    blocks: list[BlockOut]


class BlockEdit(BaseModel):
    """Manual translation of a block."""

    text: str


class BlockTranslationOut(BaseModel):
    """Current translation of a block."""

    status: str
    translation: str | None
    cells: list[list[str]] | None
    review: list[str]
    error: str | None
    manual: bool
    math: dict[str, str]


class RevisionOut(BaseModel):
    """Change of a block translation."""

    id: int
    kind: str
    previous_text: str | None
    text: str | None
    note: str
    created_at: datetime


class TermOut(BaseModel):
    """Glossary term with the number of blocks containing it."""

    id: int
    source: str
    target: str
    kind: str
    origin: str
    block_count: int


class TermIn(BaseModel):
    """Glossary term to save."""

    source: str
    target: str


class TermSave(TermIn):
    """Glossary term to save, optionally retranslating the affected blocks."""

    retranslate: bool


class AffectedOut(BaseModel):
    """Block affected by a glossary term."""

    block_id: str
    page: int
    source: str
    translation: str | None
    manual: bool


class PreviewOut(BaseModel):
    """Blocks affected by a glossary term."""

    total: int
    manual: int
    blocks: list[AffectedOut]


class ProposalOut(BaseModel):
    """Proposed translation of a block waiting for the user."""

    id: int
    block_id: str
    page: int
    source: str
    before: str | None
    after: str
    note: str
    stale: bool


class ProposalDecision(BaseModel):
    """Proposals to accept or reject."""

    ids: list[int]


class DecisionOut(BaseModel):
    """Outcome of accepting proposals."""

    applied: int
    stale: int


class QaOut(BaseModel):
    """Quality checks of a rendered book."""

    missing_glyphs: list[str]
    blank_pages: list[int]
    overflow_pages: list[int] = []
    stranded_heading_pages: list[int] = []
    expected_blocks: int
    rendered_blocks: int
    failed_blocks: int
    review_blocks: int
    page_count: int


class ChoiceOut(BaseModel):
    """Keyed choice with a display label."""

    key: str
    label: str


class ExportInfo(BaseModel):
    """Choices of the Export PDF dialog and the last quality report."""

    profiles: list[ChoiceOut]
    paper_sizes: list[ChoiceOut]
    body_fonts: list[str]
    default_profile: str
    default_paper: str
    profile_metrics: dict[str, dict[str, float | str]]
    review_count: int
    failed_count: int
    qa: QaOut | None
    has_output: bool


class ExportIn(BaseModel):
    """Layout chosen in the Export PDF dialog."""

    profile: str
    paper: str
    body_font: str
    font_size_pt: float | None
    margin: str | None


class EndpointIo(BaseModel):
    """OpenAI-compatible endpoint and model."""

    base_url: str
    model: str


class RuntimeIo(EndpointIo):
    """Local runtime endpoint, model and request concurrency."""

    concurrency: Annotated[int, Field(ge=1, le=64)]


class CloudIo(RuntimeIo):
    """Cloud endpoint, model, concurrency and rate limits."""

    requests_per_minute: Annotated[int, Field(ge=1)]
    tokens_per_minute: Annotated[int, Field(ge=1)]


class LocalIo(BaseModel):
    """Local runtime profile."""

    runtime: Literal["ollama", "vllm"]
    runtimes: dict[Literal["ollama", "vllm"], RuntimeIo]


class SettingsOut(BaseModel):
    """Saved model profiles."""

    default_profile: ProfileKey
    local: LocalIo
    cloud: CloudIo
    has_api_key: bool


class SettingsIn(BaseModel):
    """Model profiles to save; ``api_key`` ``None`` keeps the saved key."""

    default_profile: ProfileKey
    local: LocalIo
    cloud: CloudIo
    api_key: str | None


class ConnectionTest(BaseModel):
    """Endpoint to test; ``api_key`` ``None`` uses the saved key for cloud."""

    profile: ProfileKey
    base_url: str
    api_key: str | None


class ProbeRequest(BaseModel):
    """Endpoint whose best request concurrency is measured; ``api_key`` ``None`` uses
    the saved key for cloud."""

    profile: ProfileKey
    base_url: str
    model: str
    api_key: str | None


class ProbeLevelOut(BaseModel):
    """Measurement of one concurrency level."""

    concurrency: int
    requests: int
    errors: int
    seconds: float
    tokens_per_s: float
    latency_p50_s: float
    error: str


class ProbeOut(BaseModel):
    """Measured levels and the suggested concurrency (``None`` when every level failed)."""

    levels: list[ProbeLevelOut]
    suggested: int | None


class ConnectionResult(BaseModel):
    """Result of a connection test."""

    ok: bool
    models: list[str]
    error: str | None


class CharacterOut(BaseModel):
    """Character found by the preparation step."""

    name: str
    gender: str
    role: str
    age: str = "unknown"


class SourceOut(BaseModel):
    """Web page used by the preparation step."""

    title: str
    url: str


class AddressOut(BaseModel):
    """Form of address between two characters."""

    id: int
    speaker: str
    listener: str
    self_term: str
    other_term: str
    from_chapter: int
    origin: str


class AddressIn(BaseModel):
    """Form of address to save; ``from_chapter`` 0 applies it to the whole book."""

    speaker: str
    listener: str
    self_term: str
    other_term: str
    from_chapter: int = 0


class NotesOut(BaseModel):
    """Translation notes of a book."""

    book: BookOut
    prepared: bool
    summary: str
    style: str
    characters: list[CharacterOut]
    sources: list[SourceOut]
    research_message: str
    terms: list[TermOut]
    address: list[AddressOut]


class NotesIn(BaseModel):
    """Summary and style guide to save."""

    summary: str
    style: str


class UsageRow(BaseModel):
    """Model usage of one day, profile and model."""

    day: str
    profile: str
    model: str
    requests: int
    tokens_in: int
    tokens_out: int
    cost_usd: float


class OutboxStatus(BaseModel):
    """Events waiting for the outbox relay."""

    pending: int
    oldest_age_s: float | None


class UsageOut(BaseModel):
    """Model usage of the last days and the state of the event pipeline."""

    days: int
    rows: list[UsageRow]
    outbox: OutboxStatus


class SystemLinkOut(BaseModel):
    """Web UI of a backing service."""

    key: str
    label: str
    description: str
    url: str
    up: bool


class DashboardOut(BaseModel):
    """Grafana dashboard offered for embedding."""

    uid: str
    label: str


class SystemLinksOut(BaseModel):
    """Service web UIs and the Grafana dashboards to embed."""

    links: list[SystemLinkOut]
    grafana_url: str
    grafana_up: bool
    dashboards: list[DashboardOut]
    dashboard_query: str


class StorageGroupOut(BaseModel):
    """Objects of one book, of pending uploads (``uploads``) or of other keys (``other``)."""

    key: str
    title: str | None
    prefix: str | None
    objects: int
    bytes: int


class StorageOut(BaseModel):
    """Object storage usage."""

    objects: int
    bytes: int
    groups: list[StorageGroupOut]


class StorageFileOut(BaseModel):
    """One stored object."""

    key: str
    bytes: int
    modified: datetime
