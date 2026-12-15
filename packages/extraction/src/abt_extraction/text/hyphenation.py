"""Decision whether a hyphen at a line end belongs to the word."""

from collections import Counter
from collections.abc import Iterable

import regex

_WORD = regex.compile(r"\p{L}+(?:-\p{L}+)*")
_LAST_PART = regex.compile(r"(\S*\p{L})-$")
_FIRST_WORD = regex.compile(r"^\p{L}+")
_HYPHEN = "-"


class Hyphenation:
    """Vocabulary of a document used to tell compound words from hyphenated breaks."""

    def __init__(self, texts: Iterable[str]) -> None:
        """Collect the words of a document.

        Args:
            texts: Texts of the document, such as span or block texts.
        """
        self._counts: Counter[str] = Counter(
            word.casefold() for text in texts for word in _WORD.findall(text)
        )

    def keeps_hyphen(self, head: str, tail: str) -> bool:
        """Return whether a line-end hyphen stays when the broken word is joined.

        Args:
            head: Text ending with a letter and ``-``.
            tail: Text of the next line, starting with the rest of the word.

        Returns:
            True when the part before the hyphen already holds a hyphen, or when the
            document writes the joined word with a hyphen more often than without.
        """
        last = _LAST_PART.search(head.rstrip())
        if last is None:
            return False
        before = last.group(1)
        if _HYPHEN in before:
            return True
        after = _FIRST_WORD.match(tail.lstrip())
        if after is None:
            return False
        part = regex.sub(r"^.*[^\p{L}]", "", before).casefold()
        rest = after.group(0).casefold()
        return self._counts[f"{part}-{rest}"] > self._counts[f"{part}{rest}"]
