"""Loading of render settings."""

from importlib.resources import files
from pathlib import Path

import yaml
from pydantic import ValidationError

from abt_contracts.ir.rendering import RenderSettings
from abt_rendering.errors import RenderConfigError

_PACKAGED_CONFIG = files("abt_rendering") / "config" / "render.yaml"


def load_render_settings(path: Path | None) -> RenderSettings:
    """Load render settings from a YAML file.

    Args:
        path: Settings file, or ``None`` for the packaged ``render.yaml``.

    Returns:
        Validated settings.

    Raises:
        RenderConfigError: If the file cannot be read or parsed, or does not match the
            schema.
    """
    try:
        raw = path.read_text(encoding="utf-8") if path else _PACKAGED_CONFIG.read_text("utf-8")
        data = yaml.safe_load(raw)
    except (OSError, yaml.YAMLError) as exc:
        raise RenderConfigError(f"Cannot read render settings: {exc}") from exc
    try:
        return RenderSettings.model_validate(data)
    except ValidationError as exc:
        raise RenderConfigError(f"Invalid render settings: {exc}") from exc
