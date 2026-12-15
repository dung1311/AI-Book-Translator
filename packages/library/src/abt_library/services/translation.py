"""Construction of translators for stored books."""

from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import metrics
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.ir.translation import Genre, GlossaryEntry, TranslationSettings
from abt_library.services.memory import MemoryRetriever
from abt_library.services.notes import NotesStore
from abt_library.services.profiles import ProfileStore, profile_key
from abt_library.settings import RateLimitSettings
from abt_storage.cache import PostgresTranslationCache
from abt_storage.models import Book, GlossaryTerm
from abt_storage.streams import TokenBuckets
from abt_translation.providers.openai_compatible import OpenAICompatibleProvider
from abt_translation.translator import Translator

_CLOUD = "cloud"
_RATE_LIMIT_WAIT = metrics.get_meter("abt.ratelimit").create_histogram(
    "abt.ratelimit.wait", unit="s", description="Time a cloud request waited for RPM and TPM"
)


class BucketLimiter:
    """Request limiter of the provider backed by Redis token buckets."""

    def __init__(self, buckets: TokenBuckets, chars_per_token: float, rpm: int, tpm: int) -> None:
        """Create the limiter.

        Args:
            buckets: RPM and TPM buckets.
            chars_per_token: Characters per token used to estimate prompt tokens.
            rpm: Requests allowed per minute.
            tpm: Tokens allowed per minute.
        """
        self._buckets = buckets
        self._chars_per_token = chars_per_token
        self._rpm = rpm
        self._tpm = tpm

    def acquire(self, prompt_chars: int, max_output_tokens: int) -> int:
        """Wait for one request and the estimated tokens; return the reserved tokens."""
        reserved = round(prompt_chars / self._chars_per_token) + max_output_tokens
        _RATE_LIMIT_WAIT.record(self._buckets.acquire(reserved, self._rpm, self._tpm))
        return reserved

    def settle(self, reserved: int, used: int) -> None:
        """Return unused reserved tokens to the TPM bucket."""
        self._buckets.settle(reserved, used, self._tpm)


class TranslatorFactory:
    """Create translators configured with a book's profile, language and glossary."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        profiles: ProfileStore,
        base_settings: TranslationSettings,
        cloud_buckets: TokenBuckets,
        rate_limit: RateLimitSettings,
        memory: MemoryRetriever,
    ) -> None:
        """Create the factory.

        Args:
            sessions: Database session factory.
            profiles: Model profile store.
            base_settings: Settings loaded from ``translation.yaml``.
            cloud_buckets: Token buckets applied to cloud requests.
            rate_limit: Rate limit settings.
            memory: Translation memory lookup sent with untranslated batches.
        """
        self._sessions = sessions
        self._profiles = profiles
        self._base = base_settings
        self._cloud_buckets = cloud_buckets
        self._chars_per_token = rate_limit.chars_per_token
        self._notes = NotesStore(sessions)
        self._memory = memory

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

    def concurrency(self, book: Book) -> int:
        """Return the request concurrency of a book's profile."""
        return self._profiles.concurrency(profile_key(book.profile))

    @contextmanager
    def provider(
        self, book: Book
    ) -> Iterator[tuple[TranslationSettings, OpenAICompatibleProvider]]:
        """Open the model provider of a book's profile.

        Args:
            book: Book whose profile and model are used.

        Yields:
            Effective translation settings and the open provider.

        Raises:
            InvalidRequestError: If the book's profile has no address or model.
        """
        profile = profile_key(book.profile)
        settings, api_key = self._profiles.translation_settings(
            self._base, profile, book.model, book.source_lang
        )
        limiter = None
        if profile == _CLOUD:
            cloud = self._profiles.load().cloud
            limiter = BucketLimiter(
                self._cloud_buckets,
                self._chars_per_token,
                cloud.requests_per_minute,
                cloud.tokens_per_minute,
            )
        with OpenAICompatibleProvider(settings.provider, api_key, limiter) as provider:
            yield settings, provider

    @contextmanager
    def open(self, book: Book) -> Iterator[Translator]:
        """Open a translator for a book with its glossary, notes and translation memory.

        Args:
            book: Book to translate.

        Yields:
            Translator using the shared Postgres translation cache.

        Raises:
            InvalidRequestError: If the book's profile has no address or model.
        """
        with self.provider(book) as (settings, provider):
            cache = PostgresTranslationCache(
                self._sessions, settings.provider.model, settings.prompt_version
            )
            yield Translator(
                settings,
                Genre(book.genre),
                provider,
                cache,
                self.glossary(book.id),
                self._notes.book_notes(book.id),
                lambda texts: self._memory.references(book, texts),
            )
