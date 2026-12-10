"""Database engine and session factory."""

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from abt_storage.models import Base

_SQLITE_PREFIX = "sqlite"


def _sqlite_pragmas(connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
    """Enable foreign keys and write-ahead logging on a SQLite connection."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def make_engine(url: str) -> Engine:
    """Create an engine and the tables that do not exist yet.

    Args:
        url: SQLAlchemy database URL.

    Returns:
        Engine bound to the database.
    """
    is_sqlite = url.startswith(_SQLITE_PREFIX)
    engine = create_engine(url, connect_args={"check_same_thread": False} if is_sqlite else {})
    if is_sqlite:
        event.listen(engine, "connect", _sqlite_pragmas)
    Base.metadata.create_all(engine)
    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory whose objects stay readable after commit.

    Args:
        engine: Database engine.

    Returns:
        Session factory.
    """
    return sessionmaker(engine, expire_on_commit=False)
