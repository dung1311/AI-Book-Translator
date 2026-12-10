"""Alembic migrations of the application database."""

from importlib.resources import files

from alembic import command
from alembic.config import Config

_SCRIPT_LOCATION = str(files("abt_storage") / "migrations")


def alembic_config(url: str) -> Config:
    """Return an Alembic configuration for the packaged migrations.

    Args:
        url: SQLAlchemy database URL.

    Returns:
        Alembic configuration.
    """
    config = Config()
    config.set_main_option("script_location", _SCRIPT_LOCATION)
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def upgrade(url: str) -> None:
    """Apply every pending migration.

    Args:
        url: SQLAlchemy database URL.
    """
    command.upgrade(alembic_config(url), "head")
