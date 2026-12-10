"""Exceptions raised by the web application."""


class AppError(Exception):
    """Base class for application errors."""


class AppConfigError(AppError):
    """Application settings are missing or invalid."""


class NotFoundError(AppError):
    """A requested book, block or term does not exist."""


class ConflictError(AppError):
    """The request conflicts with the current state of a book."""


class InvalidRequestError(AppError):
    """The request data is invalid."""
