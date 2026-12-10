"""Exceptions raised by the render step."""


class RenderError(Exception):
    """Base class for render errors."""


class RenderConfigError(RenderError):
    """Render settings are missing or invalid."""


class RenderInputError(RenderError):
    """The render IR or source PDF cannot be used."""
