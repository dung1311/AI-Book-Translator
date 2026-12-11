"""Translation memory: embeddings of approved translations and lookup of similar passages."""

import httpx
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.ir.translation import MemoryReference
from abt_library.settings import MemorySettings
from abt_storage.models import EMBEDDING_DIMENSIONS, Book, MemoryEntry
from abt_translation.errors import ProviderError
from abt_translation.prompts import plain_text

_EMBEDDINGS_PATH = "/embeddings"


class EmbeddingClient:
    """Client of an OpenAI-compatible embeddings API."""

    def __init__(self, settings: MemorySettings, client: httpx.Client) -> None:
        """Create the client.

        Args:
            settings: Translation memory settings.
            client: HTTP client used for the requests.
        """
        self._settings = settings
        self._client = client

    @property
    def model(self) -> str:
        """Embedding model identifier."""
        return self._settings.model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return the embeddings of texts, each cut to ``max_chars``.

        Args:
            texts: Texts to embed.

        Returns:
            One vector per text, in order.

        Raises:
            ProviderError: If the request fails or a vector does not have
                ``EMBEDDING_DIMENSIONS`` dimensions.
        """
        url = f"{self._settings.embedding_url.rstrip('/')}{_EMBEDDINGS_PATH}"
        inputs = [text[: self._settings.max_chars] for text in texts]
        try:
            response = self._client.post(
                url,
                json={"model": self._settings.model, "input": inputs},
                timeout=self._settings.timeout_s,
            )
            response.raise_for_status()
            data = sorted(response.json()["data"], key=lambda entry: entry["index"])
            vectors = [[float(value) for value in entry["embedding"]] for entry in data]
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Embedding request to {url} with model {self._settings.model} failed with "
                f"HTTP {exc.response.status_code}: {exc.response.text[:300]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Embedding request to {url} failed: {exc}") from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError(f"Malformed embedding response from {url}: {exc}") from exc
        if len(vectors) != len(inputs):
            raise ProviderError(f"{url} returned {len(vectors)} embeddings for {len(inputs)}")
        for vector in vectors:
            if len(vector) != EMBEDDING_DIMENSIONS:
                raise ProviderError(
                    f"Embedding has {len(vector)} dimensions, expected {EMBEDDING_DIMENSIONS}"
                )
        return vectors


class MemoryRetriever:
    """Find approved translations of passages similar to the ones being translated."""

    def __init__(
        self, sessions: sessionmaker[Session], embedder: EmbeddingClient, settings: MemorySettings
    ) -> None:
        """Create the retriever.

        Args:
            sessions: Database session factory.
            embedder: Embeddings client.
            settings: Translation memory settings.
        """
        self._sessions = sessions
        self._embedder = embedder
        self._settings = settings

    def references(self, book: Book, texts: list[str]) -> list[MemoryReference]:
        """Return approved translations similar to texts of a book.

        Only entries of books with the same source language and embedding model are used,
        skipping an entry of the same book whose source equals the text it matched. No
        embedding request is made when no such entry exists.

        Args:
            book: Book being translated.
            texts: Plain source texts of the items being translated.

        Returns:
            Up to ``max_references`` references, nearest first, without duplicates.

        Raises:
            ProviderError: If the texts cannot be embedded.
        """
        settings = self._settings
        candidates = (
            select(MemoryEntry)
            .join(Book, Book.id == MemoryEntry.book_id)
            .where(Book.source_lang == book.source_lang)
            .where(MemoryEntry.model == self._embedder.model)
        )
        with self._sessions() as session:
            if not session.scalar(select(exists(candidates.subquery()))):
                return []
        sources = [text for text in texts if text.strip()]
        if not sources:
            return []
        vectors = self._embedder.embed(sources)
        found: dict[int, tuple[float, MemoryReference]] = {}
        with self._sessions() as session:
            for source, vector in zip(sources, vectors, strict=True):
                distance = MemoryEntry.embedding.cosine_distance(vector)
                rows = session.execute(
                    candidates.add_columns(distance.label("distance"))
                    .where(distance <= settings.max_distance)
                    .order_by(distance)
                    .limit(settings.top_k)
                ).all()
                for entry, entry_distance in rows:
                    if entry.book_id == book.id and plain_text(entry.source_text) == source:
                        continue
                    reference = MemoryReference(
                        source=plain_text(entry.source_text)[: settings.max_reference_chars],
                        target=plain_text(entry.target_text)[: settings.max_reference_chars],
                    )
                    previous = found.get(entry.id)
                    if previous is None or entry_distance < previous[0]:
                        found[entry.id] = (entry_distance, reference)
        nearest = sorted(found.values(), key=lambda pair: pair[0])
        return [reference for _distance, reference in nearest[: settings.max_references]]
