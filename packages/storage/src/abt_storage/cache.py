"""Translation cache stored in the ``translations`` table."""

from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from abt_storage.models import Translation


class PostgresTranslationCache:
    """Validated item translations shared by every book and worker."""

    def __init__(self, sessions: sessionmaker[Session], model: str, prompt_version: str) -> None:
        """Create a cache view that records the model and prompt version of new entries.

        Args:
            sessions: Database session factory.
            model: Model identifier stored with new translations.
            prompt_version: Prompt version stored with new translations.
        """
        self._sessions = sessions
        self._model = model
        self._prompt_version = prompt_version

    def get(self, key: str) -> str | None:
        """Return the cached translation of a key, or ``None`` when absent."""
        with self._sessions() as session:
            row = session.get(Translation, key)
        return None if row is None else row.text

    def put(self, key: str, text: str) -> None:
        """Store a translation; an existing entry with the same key is kept.

        Args:
            key: Cache key.
            text: Validated translation.
        """
        statement = (
            insert(Translation)
            .values(
                cache_key=key,
                text=text,
                model=self._model,
                prompt_version=self._prompt_version,
                created_at=datetime.now(UTC).replace(tzinfo=None),
            )
            .on_conflict_do_nothing(index_elements=[Translation.cache_key])
        )
        with self._sessions.begin() as session:
            session.execute(statement)
