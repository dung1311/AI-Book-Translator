"""Database engine and session factory."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str) -> Engine:
    """Create an engine with connection health checks.

    Args:
        url: SQLAlchemy database URL.

    Returns:
        Engine bound to the database.
    """
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory whose objects stay readable after commit.

    Args:
        engine: Database engine.

    Returns:
        Session factory.
    """
    return sessionmaker(engine, expire_on_commit=False)
