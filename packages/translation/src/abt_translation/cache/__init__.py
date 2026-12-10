"""Translation cache keys and the append-only cache file."""

import hashlib
import json
from pathlib import Path
from typing import Protocol

from abt_translation.errors import TranslationError


def cache_key(
    text: str,
    system: str,
    user_template: str,
    model: str,
    context: list[str],
    glossary: list[str],
) -> str:
    """Compute the cache key of one item translation.

    Args:
        text: Source text.
        system: Full system message, which embeds languages, genre prompt and version.
        user_template: User message template.
        model: Model identifier.
        context: Context texts sent with the item.
        glossary: Glossary section sent with the item.

    Returns:
        Hex SHA-256 digest.
    """
    material = json.dumps(
        [text, system, user_template, model, context, glossary], ensure_ascii=False
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class CacheStore(Protocol):
    """Storage of validated item translations by cache key."""

    def get(self, key: str) -> str | None:
        """Return the cached translation of a key, or ``None`` when absent."""
        ...

    def put(self, key: str, text: str) -> None:
        """Store a translation under a key."""
        ...


class TranslationCache:
    """Validated translations stored as JSON lines ``{"key", "text"}``."""

    def __init__(self, path: Path) -> None:
        """Load an existing cache file, or start an empty cache.

        Args:
            path: Cache file path.

        Raises:
            TranslationError: If an existing line is not a valid cache entry.
        """
        self._path = path
        self._entries: dict[str, str] = {}
        if not path.exists():
            return
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            try:
                entry = json.loads(line)
                self._entries[entry["key"]] = entry["text"]
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                raise TranslationError(f"Corrupt cache line {number} in {path}: {exc}") from exc

    def get(self, key: str) -> str | None:
        """Return the cached translation of a key, or ``None`` when absent."""
        return self._entries.get(key)

    def put(self, key: str, text: str) -> None:
        """Store a translation and append it to the cache file.

        Args:
            key: Cache key.
            text: Validated translation.
        """
        self._entries[key] = text
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"key": key, "text": text}, ensure_ascii=False) + "\n")
