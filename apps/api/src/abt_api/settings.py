"""Web application settings schema and loader."""

from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import Field, ValidationError

from abt_api.errors import AppConfigError
from abt_contracts.ir.common import StrictModel

_PACKAGED_CONFIG = files("abt_api") / "config" / "app.yaml"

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


class EventSettings(StrictModel):
    """Server-sent events settings.

    Attributes:
        poll_interval_s: Interval between change checks of the library.
    """

    poll_interval_s: PositiveFloat


class ExtractionSettings(StrictModel):
    """Extraction subprocess settings.

    Attributes:
        env: Environment variables added to the extraction process.
    """

    env: dict[str, str]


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
    """Settings of the web application.

    Attributes:
        server: HTTP server binding.
        data_dir: Directory of the database and book files.
        database_file: SQLite file name inside ``data_dir``.
        web_dist: Directory of the built web UI.
        upload: Upload limits and probes.
        events: Server-sent events settings.
        extraction: Extraction subprocess settings.
        languages: Source language choices.
        profiles: Default model profiles.
        render: Export dialog choices.
    """

    server: ServerSettings
    data_dir: Path
    database_file: str
    web_dist: Path
    upload: UploadSettings
    events: EventSettings
    extraction: ExtractionSettings
    languages: LanguageSettings
    profiles: ProfileSettings
    render: ExportSettings


def load_app_settings(path: Path | None) -> AppSettings:
    """Load application settings from a YAML file.

    Args:
        path: Settings file, or ``None`` for the packaged ``app.yaml``.

    Returns:
        Validated settings.

    Raises:
        AppConfigError: If the file cannot be read, does not match the schema, or a
            default refers to a missing choice.
    """
    try:
        raw = path.read_text(encoding="utf-8") if path else _PACKAGED_CONFIG.read_text("utf-8")
        data = yaml.safe_load(raw)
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
    if set(settings.profiles.local.runtimes) != {"ollama", "vllm"}:
        raise AppConfigError("profiles.local.runtimes must define ollama and vllm")
    return settings
