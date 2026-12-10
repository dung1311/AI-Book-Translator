"""Construction of translators for stored books."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from abt_api.files import DataLayout
from abt_api.services.profiles import ProfileStore, profile_key
from abt_contracts.ir.translation import Genre, GlossaryEntry, TranslationSettings
from abt_storage.models import Book, GlossaryTerm
from abt_translation.cache import TranslationCache
from abt_translation.providers.openai_compatible import OpenAICompatibleProvider
from abt_translation.translator import Translator


class TranslatorFactory:
    """Create translators configured with a book's profile, language and glossary."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        layout: DataLayout,
        profiles: ProfileStore,
        base_settings: TranslationSettings,
    ) -> None:
        """Create the factory.

        Args:
            sessions: Database session factory.
            layout: Data directory layout.
            profiles: Model profile store.
            base_settings: Settings loaded from ``translation.yaml``.
        """
        self._sessions = sessions
        self._layout = layout
        self._profiles = profiles
        self._base = base_settings

    @property
    def base_settings(self) -> TranslationSettings:
        """Settings loaded from ``translation.yaml``."""
        return self._base

    def glossary(self, book_id: str) -> list[GlossaryEntry]:
        """Return the glossary entries of a book ordered by source term."""
        with self._sessions() as session:
            terms = session.scalars(
                select(GlossaryTerm)
                .where(GlossaryTerm.book_id == book_id)
                .order_by(GlossaryTerm.source)
            ).all()
        return [GlossaryEntry(source=term.source, target=term.target) for term in terms]

    @contextmanager
    def open(self, book: Book) -> Iterator[Translator]:
        """Open a translator for a book.

        Args:
            book: Book to translate.

        Yields:
            Translator using the book's cache file.

        Raises:
            InvalidRequestError: If the book's profile has no address or model.
            TranslationError: If the cache file is corrupt.
        """
        settings, api_key = self._profiles.translation_settings(
            self._base, profile_key(book.profile), book.model, book.source_lang
        )
        files = self._layout.book(book.id)
        files.work_dir.mkdir(parents=True, exist_ok=True)
        cache = TranslationCache(files.cache)
        with OpenAICompatibleProvider(settings.provider, api_key) as provider:
            yield Translator(settings, Genre(book.genre), provider, cache, self.glossary(book.id))
