"""Loading and validation of inspection threshold settings."""

from importlib.resources import files
from pathlib import Path

import regex
import yaml
from docling.datamodel.pipeline_options import LayoutObjectDetectionOptions
from docling_core.types.doc.labels import DocItemLabel
from pydantic import ValidationError

from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.errors import InspectionConfigError

_PACKAGED_CONFIG = files("abt_extraction") / "config" / "inspection.yaml"


def compile_script_patterns(scripts: list[str]) -> dict[str, regex.Pattern[str]]:
    """Compile one ``\\p{Script=...}`` pattern per script name.

    Args:
        scripts: Unicode script names.

    Returns:
        Mapping from script name to its compiled character pattern.

    Raises:
        InspectionConfigError: If a name is duplicated or is not a valid Unicode script.
    """
    if len(set(scripts)) != len(scripts):
        raise InspectionConfigError(f"Duplicate script names in settings: {scripts}")
    patterns: dict[str, regex.Pattern[str]] = {}
    for name in scripts:
        try:
            patterns[name] = regex.compile(rf"\p{{Script={name}}}")
        except regex.error as exc:
            raise InspectionConfigError(f"Unknown Unicode script name: {name!r}") from exc
    return patterns


def validate_layout_settings(settings: InspectionSettings) -> None:
    """Check layout preset, body labels and label map against Docling.

    Args:
        settings: Inspection settings to check.

    Raises:
        InspectionConfigError: If the preset or a body label is unknown, or the label
            map does not cover exactly every Docling label.
    """
    presets = {preset.preset_id for preset in LayoutObjectDetectionOptions.list_presets()}
    if settings.layout.preset not in presets:
        raise InspectionConfigError(
            f"Unknown layout preset {settings.layout.preset!r}; available: {sorted(presets)}"
        )
    labels = {label.value for label in DocItemLabel}
    unknown = [label for label in settings.columns.body_labels if label not in labels]
    if unknown:
        raise InspectionConfigError(f"Unknown layout labels in columns.body_labels: {unknown}")
    mapped = set(settings.extract.label_map)
    if mapped != labels:
        raise InspectionConfigError(
            "extract.label_map must map exactly every Docling label; "
            f"missing: {sorted(labels - mapped)}, unknown: {sorted(mapped - labels)}"
        )


def validate_text_patterns(settings: InspectionSettings) -> None:
    """Check that every regular expression in the ``text`` and ``merge`` sections compiles.

    Args:
        settings: Inspection settings to check.

    Raises:
        InspectionConfigError: If a pattern is not a valid regular expression.
    """
    text = settings.text
    patterns = [
        *text.math_fonts,
        *text.ambiguous_fonts,
        *text.code_fonts,
        text.footnote_marker_pattern,
        settings.merge.ignorable_pattern,
        settings.merge.continue_end_pattern,
        settings.merge.continue_start_pattern,
    ]
    for pattern in patterns:
        try:
            regex.compile(pattern)
        except regex.error as exc:
            raise InspectionConfigError(f"Invalid regular expression {pattern!r}: {exc}") from exc


def load_inspection_settings(config_path: Path | None) -> InspectionSettings:
    """Load inspection thresholds from a YAML file.

    Args:
        config_path: Path to a YAML threshold file, or ``None`` to use the file
            bundled with the package.

    Returns:
        The validated settings.

    Raises:
        InspectionConfigError: If the file cannot be read or parsed, has missing,
            unknown or mistyped keys, or lists an invalid script name, layout
            preset, layout label or regular expression.
    """
    source = str(config_path) if config_path is not None else str(_PACKAGED_CONFIG)
    try:
        text = (
            config_path.read_text(encoding="utf-8")
            if config_path is not None
            else _PACKAGED_CONFIG.read_text(encoding="utf-8")
        )
    except OSError as exc:
        raise InspectionConfigError(f"Cannot read settings file {source}: {exc}") from exc

    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise InspectionConfigError(f"Invalid YAML in settings file {source}: {exc}") from exc

    try:
        settings = InspectionSettings.model_validate(raw)
    except ValidationError as exc:
        raise InspectionConfigError(f"Invalid settings in {source}:\n{exc}") from exc

    compile_script_patterns(settings.scripts)
    validate_layout_settings(settings)
    validate_text_patterns(settings)
    return settings
