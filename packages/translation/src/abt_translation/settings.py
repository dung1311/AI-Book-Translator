"""Loading and validation of translation settings."""

from importlib.resources import files
from pathlib import Path

import yaml
from pydantic import ValidationError

from abt_contracts.ir.translation import Genre, TranslationSettings
from abt_translation.errors import TranslationConfigError

_PACKAGED_CONFIG = files("abt_translation") / "config" / "translation.yaml"


def load_translation_settings(path: Path | None) -> TranslationSettings:
    """Load translation settings from a YAML file.

    Args:
        path: Settings file, or ``None`` for the packaged ``translation.yaml``.

    Returns:
        Validated settings.

    Raises:
        TranslationConfigError: If the file cannot be read or parsed, does not match
            the schema, or lacks a prompt for a genre.
    """
    try:
        raw = path.read_text(encoding="utf-8") if path else _PACKAGED_CONFIG.read_text("utf-8")
        data = yaml.safe_load(raw)
    except (OSError, yaml.YAMLError) as exc:
        raise TranslationConfigError(f"Cannot read translation settings: {exc}") from exc
    try:
        settings = TranslationSettings.model_validate(data)
    except ValidationError as exc:
        raise TranslationConfigError(f"Invalid translation settings: {exc}") from exc
    missing = [genre.value for genre in Genre if genre not in settings.genres]
    if missing:
        raise TranslationConfigError(f"Missing prompts for genres: {missing}")
    if settings.review.min_length_ratio >= settings.review.max_length_ratio:
        raise TranslationConfigError("review.min_length_ratio must be below max_length_ratio")
    return settings
