"""Fake model provider and in-memory translation cache."""

from collections.abc import Callable

import regex

from abt_translation.providers.openai_compatible import CompletionResult

_ITEMS_HEADER = "Items to translate:"
_ITEM = regex.compile(r"^@@ (\S+)\n(.*?)(?=^@@ |\Z)", regex.MULTILINE | regex.DOTALL)

Rewrite = Callable[[str, str], str]


def prefix_rewrite(item_id: str, text: str) -> str:
    """Return a stand-in translation: the source text after ``VI:``."""
    return f"VI: {text}"


class FakeProvider:
    """Model provider answering every item of a request through ``rewrite``.

    Attributes:
        requests: User messages received, in order.
        failures: Replies sent instead of a translation by the first requests.
    """

    def __init__(self, rewrite: Rewrite = prefix_rewrite, failures: list[str] | None = None):
        """Create a provider.

        Args:
            rewrite: Returns the translation of an item from its id and source text.
            failures: Replies returned, in order, by the first requests.
        """
        self.requests: list[str] = []
        self.failures = list(failures or [])
        self._rewrite = rewrite

    def complete(self, system: str, user: str) -> CompletionResult:
        """Return a reply translating the items of a user message."""
        self.requests.append(user)
        if self.failures:
            text = self.failures.pop(0)
        else:
            section = user.split(_ITEMS_HEADER, 1)[1]
            text = "\n".join(
                f"@@ {match.group(1)}\n{self._rewrite(match.group(1), match.group(2).strip())}"
                for match in _ITEM.finditer(section.strip())
            )
        return CompletionResult(
            text=text,
            tokens_in=len(user) // 4,
            tokens_out=len(text) // 4,
            latency_ms=1,
            finish_reason="stop",
        )


class MemoryCache:
    """Translation cache kept in a dictionary."""

    def __init__(self) -> None:
        """Create an empty cache."""
        self.entries: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        """Return the cached translation of a key, or ``None``."""
        return self.entries.get(key)

    def put(self, key: str, text: str) -> None:
        """Store a translation under a key."""
        self.entries[key] = text
