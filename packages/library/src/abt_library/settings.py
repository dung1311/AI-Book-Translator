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
    """

    stream: str
    max_len: PositiveInt
    block_ms: PositiveInt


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
        batch_concurrency: Translation batches running at once per profile kind.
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
    """

    batch_concurrency: dict[ProfileKey, PositiveInt]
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


class RateLimitSettings(StrictModel):
    """Token buckets of cloud API calls.

    Attributes:
        requests_per_minute: Requests allowed per minute.
        tokens_per_minute: Prompt plus completion tokens allowed per minute.
        chars_per_token: Characters per token used to estimate a request's tokens.
    """

    requests_per_minute: PositiveInt
    tokens_per_minute: PositiveInt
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


class LocalProfile(StrictModel):
    """Local runtime profile.

    Attributes:
        runtime: Selected runtime.
        runtimes: Endpoint per runtime.
    """

    runtime: Runtime
    runtimes: dict[Runtime, Endpoint]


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
        cloud: Cloud endpoint.
        cloud_provider: Provider overrides for cloud models.
        models_timeout_s: Timeout of model listing requests.
    """

    default_profile: ProfileKey
    local: LocalProfile
    cloud: Endpoint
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
    """

    default_profile: str
    default_paper: str
    profiles: dict[str, LayoutProfile]
    paper_sizes: dict[str, PaperSize]
    body_fonts: Annotated[list[str], Field(min_length=1)]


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
    if set(settings.jobs.batch_concurrency) != {"local", "cloud"}:
        raise AppConfigError("jobs.batch_concurrency must define local and cloud")
    if set(settings.jobs.worker_concurrency) != {"cpu", "gpu", "io"}:
        raise AppConfigError("jobs.worker_concurrency must define cpu, gpu and io")
    if set(settings.profiles.local.runtimes) != {"ollama", "vllm"}:
        raise AppConfigError("profiles.local.runtimes must define ollama and vllm")
    return settings
