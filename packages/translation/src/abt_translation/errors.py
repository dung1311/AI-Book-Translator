"""Exceptions raised by the translation step."""


class TranslationError(Exception):
    """Base class for translation errors."""


class TranslationConfigError(TranslationError):
    """Translation settings are missing or invalid."""


class SourceIrError(TranslationError):
    """The source IR file cannot be read or has an unsupported schema version."""


class ProviderError(TranslationError):
    """The model endpoint failed or returned an unusable response."""


class RateLimitedError(ProviderError):
    """The endpoint kept answering HTTP 429 beyond the waiting budget."""


class OutputTruncatedError(ProviderError):
    """The model stopped because it reached the output token limit."""


class InvalidOutputError(TranslationError):
    """The model reply does not satisfy the expected format or placeholders."""


class TranslationStopped(TranslationError):
    """The run was stopped on request before all batches were translated."""
