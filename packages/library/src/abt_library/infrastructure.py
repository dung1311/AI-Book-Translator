"""Clients of the backing services built from the application settings."""

from dataclasses import dataclass

import redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from abt_library.settings import AppSettings
from abt_storage.blobs import ObjectCache, ObjectStore
from abt_storage.db import make_engine, make_session_factory
from abt_storage.streams import LibraryEvents

_OBJECTS_DIR = "objects"


@dataclass(frozen=True)
class Infrastructure:
    """Connections shared by the services of one process.

    Attributes:
        engine: Database engine.
        sessions: Database session factory.
        store: Object storage.
        objects: Local copies of immutable objects.
        redis: Redis client with decoded responses.
        events: Library change notifications.
    """

    engine: Engine
    sessions: sessionmaker[Session]
    store: ObjectStore
    objects: ObjectCache
    redis: redis.Redis
    events: LibraryEvents

    def close(self) -> None:
        """Close the database pool and the Redis connection."""
        self.engine.dispose()
        self.redis.close()


def connect(settings: AppSettings) -> Infrastructure:
    """Create the clients of the backing services.

    Args:
        settings: Application settings.

    Returns:
        Connected clients; no request is sent until first use.
    """
    infra = settings.infrastructure
    engine = make_engine(infra.database_url)
    s3 = infra.s3
    store = ObjectStore(s3.endpoint, s3.access_key, s3.secret_key, s3.bucket, s3.region)
    client = redis.Redis.from_url(infra.redis_url, decode_responses=True)
    return Infrastructure(
        engine=engine,
        sessions=make_session_factory(engine),
        store=store,
        objects=ObjectCache(store, infra.work_dir / _OBJECTS_DIR),
        redis=client,
        events=LibraryEvents(client, settings.events.stream, settings.events.max_len),
    )
