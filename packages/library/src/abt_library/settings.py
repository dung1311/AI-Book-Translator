"""Application settings schema and loader."""

import os
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any, Literal

import regex
import yaml
from pydantic import Field, ValidationError

from abt_contracts.ir.common import StrictModel
from abt_library.errors import AppConfigError

_PACKAGED_CONFIG = files("abt_library") / "config" / "app.yaml"
_ENV_REFERENCE = regex.compile(r"\$\{([A-Z0-9_]+)\}")

PositiveInt = Annotated[int, Field(ge=1)]
PositiveFloat = Annotated[float, Field(gt=0.0)]
NonNegativeFloat = Annotated[float, Field(ge=0.0)]
Runtime = Literal["ollama", "vllm"]
ProfileKey = Literal["local", "cloud"]


class ServerSettings(StrictModel):
    """HTTP server binding.

    Attributes:
        host: Interface to listen on.
        port: TCP port.
    """

    host: str
    port: Annotated[int, Field(ge=1, le=65535)]


class UploadSettings(StrictModel):
    """Upload limits and probes.

    Attributes:
        max_bytes: Largest accepted PDF size.
        thumbnail_width_px: Width of the cover thumbnail.
        text_probe_pages: Leading pages checked for a text layer.
        language_probe_pages: Leading pages used for language detection.
    """

    max_bytes: PositiveInt
    thumbnail_width_px: PositiveInt
    text_probe_pages: PositiveInt
    language_probe_pages: PositiveInt


class S3Settings(StrictModel):
    """S3-compatible object storage.

    Attributes:
        endpoint: Endpoint URL.
        access_key: Access key id.
        secret_key: Secret access key.
        bucket: Bucket holding every object of the application.
        region: Region name sent in request signatures.
    """

    endpoint: str
    access_key: str
    secret_key: str
    bucket: str
    region: str


class TemporalSettings(StrictModel):
    """Temporal server connection.

    Attributes:
        address: Frontend host and port.
        namespace: Namespace of the application workflows.
    """

    address: str
    namespace: str


class InfrastructureSettings(StrictModel):
    """Addresses of the backing services.

    Attributes:
        database_url: SQLAlchemy URL of the Postgres database.
        redis_url: Redis URL.
        work_dir: Local directory for files fetched from object storage.
        s3: Object storage.
        temporal: Temporal server.
    """

    database_url: str
    redis_url: str
    work_dir: Path
    s3: S3Settings
    temporal: TemporalSettings


class EventSettings(StrictModel):
    """Library change notifications.

    Attributes:
        stream: Redis stream receiving one entry per library change.
        max_len: Approximate maximum entries kept in the stream.
        block_ms: Longest wait of one stream read in milliseconds.
        read_timeout_s: Socket timeout of the stream reader; longer than ``block_ms``.
    """

    stream: str
    max_len: PositiveInt
    block_ms: PositiveInt
    read_timeout_s: PositiveFloat


class RetrySettings(StrictModel):
    """Retry policy of activities.

    Attributes:
        initial_interval_s: Delay before the first retry.
        backoff: Multiplier of the delay after each retry.
        max_interval_s: Largest delay between retries.
        max_attempts: Attempts including the first one.
    """

    initial_interval_s: PositiveFloat
    backoff: Annotated[float, Field(ge=1.0)]
    max_interval_s: PositiveFloat
    max_attempts: PositiveInt


class JobSettings(StrictModel):
    """Workflow and activity settings.

    Attributes:
        worker_concurrency: Concurrent activities per worker process and task queue.
        extract_timeout_s: Longest extraction activity.
        batch_timeout_s: Longest translation batch activity.
        render_timeout_s: Longest render activity.
        short_timeout_s: Longest bookkeeping activity.
        heartbeat_interval_s: Interval of activity heartbeats.
        heartbeat_timeout_s: Time without heartbeat after which an activity is retried.
        heartbeat_throttle_s: Longest interval between heartbeats sent to the server,
            which also bounds the delay before an activity sees a cancellation.
        retry: Retry policy of activities.
        wait_timeout_s: Longest wait of the API for a workflow result.
        source_cache_size: Parsed source documents, and batch plans, kept in memory per
            process.
    """

    worker_concurrency: dict[Literal["cpu", "gpu", "io"], PositiveInt]
    extract_timeout_s: PositiveFloat
    batch_timeout_s: PositiveFloat
    render_timeout_s: PositiveFloat
    short_timeout_s: PositiveFloat
    heartbeat_interval_s: PositiveFloat
    heartbeat_timeout_s: PositiveFloat
    heartbeat_throttle_s: PositiveFloat
    retry: RetrySettings
    wait_timeout_s: PositiveFloat
    source_cache_size: PositiveInt


class RateLimitSettings(StrictModel):
    """Token buckets of cloud API calls.

    Attributes:
        chars_per_token: Characters per token used to estimate a request's tokens.
    """

    chars_per_token: PositiveFloat


class ExtractionSettings(StrictModel):
    """Extraction subprocess settings.

    Attributes:
        env: Environment variables added to the extraction process.
        table_vlm_url: OpenAI-compatible base URL of the table transcription model.
    """

    env: dict[str, str]
    table_vlm_url: str


class LanguageOption(StrictModel):
    """Source language offered when adding a book.

    Attributes:
        name: Language name used in prompts.
        label: Display label.
        letters: Regex character class matching letters of its script.
        stopwords: Lowercase frequent words used to tell languages of one script apart;
            empty for languages detected by script share.
    """

    name: str
    label: str
    letters: str
    stopwords: list[str]


class LanguageSettings(StrictModel):
    """Source language choices and detection thresholds.

    Attributes:
        default: Name of the language chosen when detection finds nothing.
        min_script_share: Minimum share of a script among letters for detection.
        options: Offered languages, checked in order.
    """

    default: str
    min_script_share: Annotated[float, Field(gt=0.0, le=1.0)]
    options: Annotated[list[LanguageOption], Field(min_length=1)]


class Endpoint(StrictModel):
    """OpenAI-compatible endpoint and model.

    Attributes:
        base_url: API base URL.
        model: Model identifier, empty when not chosen.
    """

    base_url: str
    model: str


class RuntimeEndpoint(Endpoint):
    """Endpoint and model of a local runtime with its request concurrency.

    Attributes:
        concurrency: Translation batches of one book, and independent preparation
            requests, running at once.
    """

    concurrency: Annotated[int, Field(ge=1, le=64)]


class CloudEndpoint(RuntimeEndpoint):
    """Cloud endpoint, model, concurrency and rate limits.

    Attributes:
        requests_per_minute: Requests allowed per minute across all books.
        tokens_per_minute: Prompt plus completion tokens allowed per minute across all
            books.
    """

    requests_per_minute: PositiveInt
    tokens_per_minute: PositiveInt


class LocalProfile(StrictModel):
    """Local runtime profile.

    Attributes:
        runtime: Selected runtime.
        runtimes: Endpoint per runtime.
    """

    runtime: Runtime
    runtimes: dict[Runtime, RuntimeEndpoint]


class CloudProvider(StrictModel):
    """Provider settings replacing ``translation.yaml`` values for cloud models.

    Attributes:
        reasoning_effort: Reasoning effort, or ``None`` to omit the parameter.
        context_window: Context length of cloud models in tokens.
        max_output_tokens: Maximum completion tokens per request.
    """

    reasoning_effort: Literal["none", "low", "medium", "high"] | None
    context_window: PositiveInt
    max_output_tokens: PositiveInt


class ProfileSettings(StrictModel):
    """Model profiles used until the user saves the Settings page.

    Attributes:
        default_profile: Profile preselected when adding a book.
        local: Local runtime profile.
        cloud: Cloud endpoint, model and limits.
        cloud_provider: Provider overrides for cloud models.
        models_timeout_s: Timeout of model listing requests.
    """

    default_profile: ProfileKey
    local: LocalProfile
    cloud: CloudEndpoint
    cloud_provider: CloudProvider
    models_timeout_s: PositiveFloat


class LayoutProfile(StrictModel):
    """Layout profile of the Export PDF dialog.

    Attributes:
        label: Display label.
        font_size_pt: Body font size in points.
        line_height: Line height relative to the font size.
        margin: CSS ``@page`` margin value.
    """

    label: str
    font_size_pt: PositiveFloat
    line_height: PositiveFloat
    margin: str


class PaperSize(StrictModel):
    """Paper size choice.

    Attributes:
        label: Display label.
        css: CSS ``@page`` size value.
    """

    label: str
    css: str


class ExportSettings(StrictModel):
    """Choices of the Export PDF dialog.

    Attributes:
        default_profile: Key of the preselected layout profile.
        default_paper: Key of the preselected paper size.
        profiles: Layout profiles by key.
        paper_sizes: Paper sizes by key.
        body_fonts: Body font families offered.
        min_lines_after_heading: Body lines that must fit between a heading and the
            bottom margin; a heading with less room is reported by the QA check.
    """

    default_profile: str
    default_paper: str
    profiles: dict[str, LayoutProfile]
    paper_sizes: dict[str, PaperSize]
    body_fonts: Annotated[list[str], Field(min_length=1)]
    min_lines_after_heading: Annotated[float, Field(gt=0.0)]


class ResearchSettings(StrictModel):
    """Web research of a book through SearXNG.

    Attributes:
        searxng_url: Base URL of the SearXNG instance.
        query: Search query template; ``{title}`` and ``{author}`` are substituted.
        isbn_query: Second search query template used when the book prints an ISBN;
            ``{isbn}`` is substituted.
        isbn_pages: Pages searched for an ISBN at the start and at the end of a book.
        max_results: Search results considered.
        max_pages: Pages downloaded and read.
        page_chars: Characters kept from each page.
        max_page_bytes: Largest page downloaded.
        timeout_s: Timeout of each HTTP request.
        preferred_domains: Domains read first, in order.
    """

    searxng_url: str
    query: str
    isbn_query: str
    isbn_pages: PositiveInt
    max_results: PositiveInt
    max_pages: PositiveInt
    page_chars: PositiveInt
    max_page_bytes: PositiveInt
    timeout_s: PositiveFloat
    preferred_domains: list[str]


class PreparationPrompts(StrictModel):
    """Prompt templates of the preparation step.

    Attributes:
        brief_system: System message of the book brief.
        brief_user: User message of the book brief; ``{title}``, ``{author}``,
            ``{source_lang}``, ``{excerpt}`` and ``{pages}`` are substituted.
        brief_retry: Instruction appended to the brief request when the summary is
            written in another script.
        terms_system: System message of term extraction; ``{genre_rules}`` is
            substituted.
        terms_user: User message of term extraction; ``{text}`` is substituted.
        terms_rules: Extraction rules per genre.
        signals_system: System message choosing glossary terms among emphasized phrases.
        signals_user: User message choosing glossary terms; ``{summary}`` and
            ``{phrases}`` are substituted.
        translate_system: System message of term translation; ``{source_lang}``,
            ``{target_lang}`` and ``{language_rule}`` (the line of ``language_rules``
            for the source language, or nothing) are substituted.
        language_rules: Term translation rule per source language name.
        translate_user: User message of term translation; ``{summary}`` and
            ``{terms}`` are substituted.
        review_system: System message reviewing all term translations together;
            ``{drop}`` (``review_drop``) is substituted.
        review_user: User message of the term review; ``{summary}`` and ``{terms}``
            are substituted.
        address_system: System message of forms of address.
        address_user: User message of forms of address; ``{summary}``,
            ``{characters}``, ``{pairs}`` (excerpts) and ``{lines}`` (lines to
            complete) are substituted.
        address_line: One line to complete; ``{speaker}``, ``{listener}`` and
            ``{blank}`` are substituted.
        address_excerpt: One excerpt of a pair; ``{chapter}`` and ``{text}`` are
            substituted.
        style_system: System message of the style guide.
        style_user: User message of the style guide; ``{genre}``, ``{summary}`` and
            ``{samples}`` are substituted.
    """

    brief_system: str
    brief_user: str
    brief_retry: str
    terms_system: str
    terms_user: str
    terms_rules: dict[str, str]
    signals_system: str
    signals_user: str
    translate_system: str
    language_rules: dict[str, str]
    translate_user: str
    review_system: str
    review_user: str
    address_system: str
    address_user: str
    address_line: str
    address_excerpt: str
    style_system: str
    style_user: str


class PreparationSettings(StrictModel):
    """Preparation step: brief, glossary, forms of address and style guide.

    Attributes:
        research: Web research settings.
        excerpt_chars: Characters of the book opening sent with the brief.
        summary_chars: Longest summary kept.
        chunk_chars: Characters of each term extraction chunk.
        max_chunks: Most chunks read; longer books are sampled evenly.
        min_term_count: Fewest occurrences of a kept term.
        max_terms: Most generated terms kept.
        term_batch: Terms translated per request.
        review_batch: Terms reviewed per request.
        review_drop: Translation the term review gives to terms it removes.
        term_context_chars: Characters of the example sentence sent with a term.
        term_stop_words: Generated terms dropped, compared case-insensitively.
        term_stop_prefixes: Prefixes of generated descriptive phrases that are dropped.
        signal_max_words: Most words of an emphasized phrase considered as a term.
        signal_min_letters: Fewest letters of an emphasized phrase, or of its base form.
        signal_batch: Emphasized phrases sent per request.
        abbreviation_skip_words: Words left out of the initials of an abbreviation's
            long form.
        name_titles: Words before a name ignored when grouping names, without dots.
        capitalized_term_genres: Genres whose generated glossary keeps only terms
            starting with a capital letter.
        max_characters: Most characters considered for forms of address.
        max_pairs: Most character pairs sent for forms of address.
        pair_window_blocks: Consecutive blocks searched for two characters together.
        pair_batch: Character pairs per request.
        evidence_per_pair: Excerpts sent per pair.
        evidence_chars: Characters of each excerpt.
        dialogue_marks: Characters that mark dialogue.
        style_samples: Excerpts sent for the style guide.
        style_chars: Longest style guide kept.
        timeout_s: Start-to-close timeout of the preparation activity.
        prompts: Prompt templates.
    """

    research: ResearchSettings
    excerpt_chars: PositiveInt
    summary_chars: PositiveInt
    chunk_chars: PositiveInt
    max_chunks: PositiveInt
    min_term_count: PositiveInt
    max_terms: PositiveInt
    term_batch: PositiveInt
    review_batch: PositiveInt
    review_drop: Annotated[str, Field(min_length=1)]
    term_context_chars: PositiveInt
    term_stop_words: list[str]
    term_stop_prefixes: tuple[str, ...]
    signal_max_words: PositiveInt
    signal_min_letters: PositiveInt
    signal_batch: PositiveInt
    abbreviation_skip_words: list[str]
    name_titles: list[str]
    capitalized_term_genres: list[str]
    max_characters: PositiveInt
    max_pairs: PositiveInt
    pair_window_blocks: PositiveInt
    pair_batch: PositiveInt
    evidence_per_pair: PositiveInt
    evidence_chars: PositiveInt
    dialogue_marks: str
    style_samples: PositiveInt
    style_chars: PositiveInt
    timeout_s: PositiveFloat
    prompts: PreparationPrompts


class AddressCheckPrompts(StrictModel):
    """Prompt templates of the address check.

    Attributes:
        system: System message.
        user: User message; ``{rules}`` and ``{passages}`` are substituted.
        reason: Review reason of a flagged block; ``{speaker}``, ``{listener}``,
            ``{used}`` and ``{agreed}`` are substituted.
        self_slot: Slot name the model writes for a word referring to the speaker.
        rule: One form of address; ``{speaker}``, ``{listener}``, ``{self_term}`` and
            ``{other_term}`` are substituted.
        passage: One passage; ``{id}``, ``{source}`` and ``{translation}`` are
            substituted.
    """

    system: str
    user: str
    reason: str
    self_slot: str
    rule: str
    passage: str


class AddressCheckSettings(StrictModel):
    """Check of the forms of address in translated dialogue, run after translation.

    Attributes:
        genres: Genres whose books are checked.
        profiles: Profile kinds (``local``, ``cloud``) whose books are checked.
        blocks_per_request: Passages sent per request.
        max_rules: Most forms of address sent per request.
        passage_chars: Characters of the source and of the translation sent per passage.
        reason_chars: Longest reason kept per flagged block.
        third_person_words: Words that turn the word before them into a third-person
            reference, which is not a form of address.
        plural_prefixes: First words of plural pronouns, which are not forms of
            address between two characters.
        prompts: Prompt templates.
    """

    genres: list[str]
    profiles: list[str]
    blocks_per_request: PositiveInt
    max_rules: PositiveInt
    passage_chars: PositiveInt
    reason_chars: PositiveInt
    third_person_words: list[str]
    plural_prefixes: list[str]
    prompts: AddressCheckPrompts


class RelaySettings(StrictModel):
    """Outbox relay loop.

    Attributes:
        batch_size: Outbox rows published per transaction.
        poll_interval_s: Wait after a poll that found no rows.
        flush_timeout_s: Longest wait for Kafka to acknowledge a batch.
        retry_delay_s: Wait after a failed batch.
        monitor_timeout_s: Timeout of each cluster request made for the lag and DLQ gauges.
    """

    batch_size: PositiveInt
    poll_interval_s: PositiveFloat
    flush_timeout_s: PositiveFloat
    retry_delay_s: PositiveFloat
    monitor_timeout_s: PositiveFloat


class ConsumerSettings(StrictModel):
    """Behavior shared by the Kafka consumers.

    Attributes:
        max_attempts: Handling attempts of one message before it goes to the DLQ.
        retry_backoff_s: Wait before the first retry, doubled after each attempt.
        poll_timeout_s: Longest wait of one poll.
        session_timeout_ms: Kafka consumer group session timeout.
    """

    max_attempts: PositiveInt
    retry_backoff_s: PositiveFloat
    poll_timeout_s: PositiveFloat
    session_timeout_ms: PositiveInt


class ModelPrice(StrictModel):
    """Price of a model in US dollars per million tokens.

    Attributes:
        input: Price of prompt tokens.
        output: Price of completion tokens.
    """

    input: NonNegativeFloat
    output: NonNegativeFloat


class MemorySettings(StrictModel):
    """Translation memory embeddings.

    Attributes:
        embedding_url: Base URL of an OpenAI-compatible embeddings API.
        model: Embedding model identifier; its vectors have 1024 dimensions.
        timeout_s: Request timeout.
        max_chars: Longest source text embedded.
        top_k: Nearest entries looked up per translated item.
        max_distance: Largest cosine distance of a used entry.
        max_references: Most entries sent with one batch.
        max_reference_chars: Longest source or target text of a sent entry.
    """

    embedding_url: str
    model: str
    timeout_s: PositiveFloat
    max_chars: PositiveInt
    top_k: PositiveInt
    max_distance: Annotated[float, Field(gt=0.0, le=2.0)]
    max_references: PositiveInt
    max_reference_chars: PositiveInt


class NotifierSettings(StrictModel):
    """Job notifications.

    Attributes:
        stream: Redis stream read by the web UI.
        max_len: Approximate maximum entries kept in the stream.
        webhook_url: URL receiving a JSON POST per notification; empty disables it.
        timeout_s: Webhook request timeout.
        alerts_token: Bearer token Grafana sends to ``POST /api/alerts``; empty
            rejects every alert.
    """

    stream: str
    max_len: PositiveInt
    webhook_url: str
    timeout_s: PositiveFloat
    alerts_token: str


class KafkaSettings(StrictModel):
    """Kafka cluster, outbox relay and consumers.

    Attributes:
        bootstrap_servers: Comma-separated broker addresses.
        client_id: Client id prefix.
        relay: Outbox relay settings.
        consumers: Consumer settings.
        prices: Model prices by model identifier; unlisted models cost 0.
        memory: Translation memory settings.
        notifier: Notification settings.
    """

    bootstrap_servers: str
    client_id: str
    relay: RelaySettings
    consumers: ConsumerSettings
    prices: dict[str, ModelPrice]
    memory: MemorySettings
    notifier: NotifierSettings


class TelemetrySettings(StrictModel):
    """OpenTelemetry export.

    Attributes:
        otlp_endpoint: Base URL of an OTLP/HTTP receiver; empty disables export.
        export_interval_s: Interval between metric exports in seconds.
        environment: ``deployment.environment.name`` resource attribute.
        gpu_metrics_queues: Worker task queues whose process exports GPU gauges.
    """

    otlp_endpoint: str
    export_interval_s: PositiveInt
    environment: str
    gpu_metrics_queues: list[str]


class ProbeSettings(StrictModel):
    """Concurrency probe of the Settings page.

    Attributes:
        levels: Concurrency levels measured, in increasing order.
        min_requests: Fewest requests sent per level.
        requests_per_level: Requests sent per unit of concurrency.
        min_gain: Throughput gain over the best lower level a level must reach for
            the probe to go on and to be suggested.
        max_output_tokens: Completion limit of each request.
        system: System message of the request.
        user: User message of the request.
    """

    levels: Annotated[list[PositiveInt], Field(min_length=1)]
    min_requests: PositiveInt
    requests_per_level: PositiveInt
    min_gain: Annotated[float, Field(ge=0.0)]
    max_output_tokens: PositiveInt
    system: str
    user: str


class SystemLink(StrictModel):
    """Web UI of a backing service shown on the System page.

    Attributes:
        key: Identifier.
        label: Name shown to the user.
        description: What the UI shows.
        url: Address opened by the browser.
        probe_url: Address the API requests to check that the service is up.
    """

    key: str
    label: str
    description: str
    url: str
    probe_url: str


class Dashboard(StrictModel):
    """Grafana dashboard embedded on the System page.

    Attributes:
        uid: Dashboard uid.
        label: Name shown to the user.
    """

    uid: str
    label: str


class SystemSettings(StrictModel):
    """System page settings.

    Attributes:
        links: Web UIs of backing services.
        grafana_link: Key of the link whose URL serves the embedded dashboards.
        dashboards: Dashboards offered for embedding, the first shown by default.
        dashboard_query: Query string appended to embedded dashboard URLs.
        probe_timeout_s: Timeout of each service probe.
    """

    links: list[SystemLink]
    grafana_link: str
    dashboards: Annotated[list[Dashboard], Field(min_length=1)]
    dashboard_query: str
    probe_timeout_s: PositiveFloat


class AppSettings(StrictModel):
    """Settings shared by the API and the workers.

    Attributes:
        server: HTTP server binding.
        web_dist: Directory of the built web UI.
        infrastructure: Backing services.
        upload: Upload limits and probes.
        events: Library change notifications.
        extraction: Extraction subprocess settings.
        jobs: Workflow and activity settings.
        rate_limit: Cloud API token buckets.
        languages: Source language choices.
        profiles: Default model profiles.
        render: Export dialog choices.
        preparation: Preparation step settings.
        address_check: Address check settings.
        kafka: Event pipeline settings.
        telemetry: OpenTelemetry settings.
        system: System page settings.
        probe: Concurrency probe settings.
    """

    server: ServerSettings
    web_dist: Path
    infrastructure: InfrastructureSettings
    upload: UploadSettings
    events: EventSettings
    extraction: ExtractionSettings
    jobs: JobSettings
    rate_limit: RateLimitSettings
    languages: LanguageSettings
    profiles: ProfileSettings
    render: ExportSettings
    preparation: PreparationSettings
    address_check: AddressCheckSettings
    kafka: KafkaSettings
    telemetry: TelemetrySettings
    system: SystemSettings
    probe: ProbeSettings


def expand_env(value: Any) -> Any:
    """Replace every ``${NAME}`` in the strings of parsed YAML with the variable ``NAME``.

    Args:
        value: Parsed YAML value (mapping, list, string or scalar).

    Returns:
        The value with references in every string replaced.

    Raises:
        AppConfigError: If a referenced variable is not set.
    """

    def replace(match: regex.Match[str]) -> str:
        name = match.group(1)
        variable = os.environ.get(name)
        if variable is None:
            raise AppConfigError(f"Environment variable {name} is not set")
        return variable

    if isinstance(value, str):
        return _ENV_REFERENCE.sub(replace, value)
    if isinstance(value, dict):
        return {key: expand_env(item) for key, item in value.items()}
    if isinstance(value, list):
        return [expand_env(item) for item in value]
    return value


def load_app_settings(path: Path | None) -> AppSettings:
    """Load application settings from a YAML file.

    Args:
        path: Settings file, or ``None`` for the packaged ``app.yaml``.

    Returns:
        Validated settings.

    Raises:
        AppConfigError: If the file cannot be read, references a missing environment
            variable, does not match the schema, or a default refers to a missing choice.
    """
    try:
        raw = path.read_text(encoding="utf-8") if path else _PACKAGED_CONFIG.read_text("utf-8")
        data = expand_env(yaml.safe_load(raw))
        settings = AppSettings.model_validate(data, strict=False)
    except (OSError, yaml.YAMLError) as exc:
        raise AppConfigError(f"Cannot read app settings: {exc}") from exc
    except ValidationError as exc:
        raise AppConfigError(f"Invalid app settings: {exc}") from exc
    names = [option.name for option in settings.languages.options]
    if settings.languages.default not in names:
        raise AppConfigError(f"languages.default {settings.languages.default!r} not in options")
    if settings.render.default_profile not in settings.render.profiles:
        raise AppConfigError("render.default_profile is not a key of render.profiles")
    if settings.render.default_paper not in settings.render.paper_sizes:
        raise AppConfigError("render.default_paper is not a key of render.paper_sizes")
    if settings.system.grafana_link not in {link.key for link in settings.system.links}:
        raise AppConfigError("system.grafana_link is not a key of system.links")
    if set(settings.jobs.worker_concurrency) != {"cpu", "gpu", "io"}:
        raise AppConfigError("jobs.worker_concurrency must define cpu, gpu and io")
    if set(settings.profiles.local.runtimes) != {"ollama", "vllm"}:
        raise AppConfigError("profiles.local.runtimes must define ollama and vllm")
    return settings
