"""Preparation of a book before translation: brief, glossary, address and style."""

import hashlib
import logging
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from itertools import combinations
from typing import TypeVar
from urllib.parse import urlparse

import httpx
import regex
import trafilatura

from abt_contracts.ir.book import BlockType, BookDocument, StyleMark
from abt_contracts.ir.translation import Genre
from abt_library.settings import PreparationSettings, ResearchSettings
from abt_translation.errors import OutputTruncatedError
from abt_translation.prompts import plain_text, term_pattern

_TEXT_TYPES = frozenset(
    {
        BlockType.CHAPTER,
        BlockType.SECTION,
        BlockType.HEADING,
        BlockType.PARAGRAPH,
        BlockType.LIST_ITEM,
        BlockType.CAPTION,
        BlockType.FOOTNOTE,
    }
)
_SIGNAL_TYPES = frozenset({BlockType.PARAGRAPH, BlockType.LIST_ITEM})
_TAG_TOKEN = regex.compile(r"<(/?)([A-Za-z][A-Za-z0-9_]*)(/?)>")
_PHRASE_EDGES = " \t\n.,;:!?()[]{}\"'\u201c\u201d\u2018\u2019"
_MAX_SUFFIX_CHARS = 3
_KINDS = ("person", "place", "organization", "term")
_NAME_KINDS = frozenset({"person"})
_EMPHASIS_KINDS = frozenset({"italic", "bold"})
_NONE_REPLY = "NONE"
_SUMMARY_PREFIX = "SUMMARY:"
_CHARACTER_PREFIX = "CHARACTER:"
_FIELD_SEPARATOR = "|"
_TERM_SEPARATOR = "=>"
_PAIR_SEPARATOR = "->"
_LIST_BULLET = regex.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")
_WHITESPACE = regex.compile(r"\s+")
_TERM_QUOTES = " \"'\u201c\u201d\u2018\u2019"
_MIN_TERM_CHARS = 2
_MAX_TERM_WORDS = 6
_NO_PAGES = "(none)"
_UNKNOWN = "unknown"
_GENDERS = {
    "male": "male",
    "m": "male",
    "nam": "male",
    "female": "female",
    "f": "female",
    "nữ": "female",
    "nu": "female",
}
_AGES = {
    "child": "child",
    "young": "young",
    "adult": "adult",
    "elderly": "elderly",
    "old": "elderly",
    "trẻ em": "child",
    "trẻ": "young",
    "trưởng thành": "adult",
    "già": "elderly",
}
_ARROWS = regex.compile(r"\s*(?:\u2192|=>|\u2014>|\u2013>)\s*")
_HAN = regex.compile(r"\p{Han}")
_NAME_TOKEN = regex.compile(r"[\p{L}\p{M}'\u2019-]+")
_BLANK = "?"
_LABEL = regex.compile(r"^[\p{L} ]{1,20}[:=]\s*")
_TERM_WORD = regex.compile(r"\p{L}{4,}")
_ABBREVIATION = regex.compile(r"\s\((\p{Lu}[\p{Lu}\d]*\p{Lu}[\p{Lu}\d]*)s?\)")
_ABBREVIATION_WORD = regex.compile(r"[\p{L}][\p{L}\d'-]*")
_LONG_FORM_CHARS = 120
_ISBN = regex.compile(
    r"ISBN(?:-1[03])?:?\s*((?:\d[\s-]?){9}[\dXx](?:[\s-]?\d){0,3})", regex.IGNORECASE
)
_ISBN_SEPARATORS = regex.compile(r"[\s-]")
_ISBN13_LENGTH = 13
_ISBN10_LENGTH = 10
_ISBN13_PREFIXES = ("978", "979")

_log = logging.getLogger(__name__)

Complete = Callable[[str, str], str]
Progress = Callable[[int, int], None]


@dataclass(frozen=True)
class Character:
    """A character found by the brief.

    Attributes:
        name: Name as written in the book.
        gender: ``male``, ``female`` or ``unknown``.
        role: Short role description.
        age: ``child``, ``young``, ``adult``, ``elderly`` or ``unknown``.
    """

    name: str
    gender: str
    role: str
    age: str = "unknown"


@dataclass(frozen=True)
class Source:
    """A web page used by the brief.

    Attributes:
        title: Page title.
        url: Page URL.
    """

    title: str
    url: str


@dataclass(frozen=True)
class Brief:
    """Summary and characters of a book.

    Attributes:
        summary: Summary in the target language.
        characters: Important characters.
        sources: Web pages used.
    """

    summary: str
    characters: list[Character]
    sources: list[Source]


@dataclass(frozen=True)
class Research:
    """Outcome of the web research.

    Attributes:
        pages: Text of each page read, with its source.
        message: Human-readable outcome.
    """

    pages: list[tuple[Source, str]]
    message: str


@dataclass(frozen=True)
class CharacterGroup:
    """Names that refer to one character.

    Attributes:
        name: Display name.
        aliases: Every name of the character, including ``name``.
    """

    name: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Term:
    """A generated glossary term.

    Attributes:
        source: Term as written in the book.
        kind: Term kind.
        count: Occurrences in the book.
        target: Translation.
    """

    source: str
    kind: str
    count: int
    target: str


@dataclass(frozen=True)
class Address:
    """A generated form of address.

    Attributes:
        speaker: Speaking character.
        listener: Character spoken to.
        self_term: Word for the speaker.
        other_term: Word for the listener.
        from_chapter: First chapter the form applies to; 0 for the whole book.
    """

    speaker: str
    listener: str
    self_term: str
    other_term: str
    from_chapter: int = 0


@dataclass
class Preparation:
    """Everything produced by the preparation step.

    Attributes:
        brief: Summary, characters and sources.
        terms: Generated glossary terms.
        address: Generated forms of address.
        style: Style guide.
        research_message: Outcome of the web research, empty when not run.
        skipped_requests: Requests whose reply was cut off and ignored.
    """

    brief: Brief
    terms: list[Term] = field(default_factory=list)
    address: list[Address] = field(default_factory=list)
    style: str = ""
    research_message: str = ""
    skipped_requests: int = 0


def book_identity(title: str, author: str, isbn: str = "") -> str:
    """Return the cache identity of a book from its ISBN, or else its title and author."""
    normalized = (
        f"isbn:{isbn}"
        if isbn
        else "|".join(_WHITESPACE.sub(" ", text).strip().casefold() for text in (title, author))
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _valid_isbn(digits: str) -> bool:
    """Return whether 10 or 13 ISBN characters have a valid check digit."""
    if len(digits) == _ISBN13_LENGTH:
        if not digits.isdigit() or not digits.startswith(_ISBN13_PREFIXES):
            return False
        total = sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(digits))
        return total % 10 == 0
    if len(digits) == _ISBN10_LENGTH and digits[:-1].isdigit():
        check = 10 if digits[-1] in "Xx" else int(digits[-1]) if digits[-1].isdigit() else -1
        if check < 0:
            return False
        total = sum((10 - index) * int(digit) for index, digit in enumerate(digits[:-1])) + check
        return total % 11 == 0
    return False


def book_isbn(document: BookDocument, pages: int) -> str:
    """Return the first valid ISBN printed in the first or last pages of a book.

    ISBN-13 is preferred over ISBN-10. Text is searched after the word ``ISBN``.

    Args:
        document: Source IR of the book.
        pages: Pages searched at the start and at the end of the book.

    Returns:
        The ISBN digits (with ``X`` for an ISBN-10 check digit of 10), or ``""``.
    """
    last = max((box.page for block in document.blocks for box in block.layout.boxes), default=0)
    found: list[str] = []
    for block in document.blocks:
        if not any(box.page <= pages or box.page > last - pages for box in block.layout.boxes):
            continue
        for match in _ISBN.finditer(plain_text(block.text)):
            digits = _ISBN_SEPARATORS.sub("", match.group(1))
            for candidate in (digits, digits[:_ISBN10_LENGTH]):
                if _valid_isbn(candidate):
                    found.append(candidate.upper())
                    break
    return next((isbn for isbn in found if len(isbn) == _ISBN13_LENGTH), found[0] if found else "")


def text_blocks(document: BookDocument) -> list[str]:
    """Return the plain text of every prose block in reading order."""
    return [
        plain_text(block.text).strip()
        for block in document.blocks
        if block.type in _TEXT_TYPES and plain_text(block.text).strip()
    ]


def numbered_blocks(document: BookDocument) -> list[tuple[int, str]]:
    """Return the plain text of every prose block with its chapter number.

    The chapter number counts the non-empty chapter headings before or at the block,
    as translation batches do; text before the first chapter is chapter 0.
    """
    numbered: list[tuple[int, str]] = []
    chapter = 0
    for block in document.blocks:
        text = plain_text(block.text).strip()
        if block.type == BlockType.CHAPTER and text:
            chapter += 1
        if block.type in _TEXT_TYPES and text:
            numbered.append((chapter, text))
    return numbered


def chapter_texts(document: BookDocument) -> list[str]:
    """Return the plain prose text of each chapter in reading order.

    Text before the first chapter heading belongs to the first chapter; a book
    without chapter headings is one chapter.
    """
    chapters: list[list[str]] = [[]]
    for block in document.blocks:
        if block.type == BlockType.CHAPTER and any(chapters[-1]):
            chapters.append([])
        text = plain_text(block.text).strip()
        if block.type in _TEXT_TYPES and text:
            chapters[-1].append(text)
    return ["\n".join(texts) for texts in chapters if texts]


def _prose_and_spans(document: BookDocument, kept: set[str]) -> tuple[str, list[tuple[int, int]]]:
    """Return the plain text of the paragraphs and list items of a book, outside kept
    sections, and the offsets of its italic and bold spans.

    Args:
        document: Source IR of the book.
        kept: Ids of blocks in sections kept in the source language.

    Returns:
        Block texts joined by newlines, and ``(start, end)`` offsets in that text.
    """
    parts: list[str] = []
    spans: list[tuple[int, int]] = []
    offset = 0
    for block in document.blocks:
        if block.type not in _SIGNAL_TYPES or block.id in kept:
            continue
        pieces: list[str] = []
        length = 0
        position = 0
        opened: dict[str, int] = {}
        for match in _TAG_TOKEN.finditer(block.text):
            piece = block.text[position : match.start()]
            pieces.append(piece)
            length += len(piece)
            position = match.end()
            closing, name, self_closing = match.groups()
            if self_closing:
                continue
            if not closing:
                opened[name] = length
            elif name in opened:
                start = opened.pop(name)
                mark = block.marks.get(name)
                if isinstance(mark, StyleMark) and mark.kind in _EMPHASIS_KINDS:
                    spans.append((offset + start, offset + length))
        tail = block.text[position:]
        pieces.append(tail)
        length += len(tail)
        parts.append("".join(pieces))
        offset += length + 1
    return "\n".join(parts), spans


def emphasized_phrases(
    document: BookDocument, kept: set[str], max_words: int, min_letters: int
) -> list[str]:
    """Return the phrases printed in italics or bold where they first occur in a book.

    Only paragraphs and list items outside kept sections are read.

    Args:
        document: Source IR of the book.
        kept: Ids of blocks in sections kept in the source language.
        max_words: Most words of a phrase.
        min_letters: Fewest letters of a phrase.

    Returns:
        Phrases without surrounding punctuation, in order of first occurrence and
        without case-insensitive duplicates.
    """
    prose, spans = _prose_and_spans(document, kept)
    found: dict[str, str] = {}
    for start, end in spans:
        phrase = prose[start:end].strip(_PHRASE_EDGES)
        folded = phrase.casefold()
        if (
            folded in found
            or not 1 <= len(phrase.split()) <= max_words
            or sum(char.isalpha() for char in phrase) < min_letters
        ):
            continue
        first = term_pattern(phrase).search(prose, 0, end)
        found[folded] = phrase if first is not None and first.start() >= start else ""
    return [phrase for phrase in found.values() if phrase]


def defined_abbreviations(
    document: BookDocument, kept: set[str], skip_words: frozenset[str]
) -> list[str]:
    """Return abbreviations defined in a book together with their long forms.

    A definition is a long form followed by its abbreviation in parentheses, as in
    "multi-version concurrency control (MVCC)"; the initials of the long form, without
    ``skip_words``, must spell the letters of the abbreviation.

    Args:
        document: Source IR of the book.
        kept: Ids of blocks in sections kept in the source language.
        skip_words: Folded words left out of the initials, such as ``of`` and ``and``.

    Returns:
        Long forms and abbreviations in order of first definition, without
        case-insensitive duplicates.
    """
    prose, _spans = _prose_and_spans(document, kept)
    found: dict[str, str] = {}
    for match in _ABBREVIATION.finditer(prose):
        abbreviation = match.group(1)
        letters = [char for char in abbreviation.casefold() if char.isalpha()]
        words = _ABBREVIATION_WORD.findall(
            prose[max(0, match.start() - _LONG_FORM_CHARS) : match.start()]
        )
        initials: list[str] = []
        start = len(words)
        while start > 0 and len(initials) < len(letters):
            start -= 1
            parts = words[start].split("-")
            if words[start].casefold() in skip_words:
                continue
            initials[:0] = [part[0].casefold() for part in parts if part]
        if initials != letters or start == len(words):
            continue
        long_form = " ".join(words[start:])
        for phrase in (long_form, abbreviation):
            found.setdefault(phrase.casefold(), phrase)
    return list(found.values())


def related_order(sources: list[str], suffix: str = "") -> list[int]:
    """Order terms so that terms sharing a word of four letters or more are adjacent.

    Terms are grouped transitively by shared words, compared case-insensitively and
    without a word ending matching ``suffix``. Groups keep the position of their first
    term, and terms keep their order within a group.

    Args:
        sources: Terms in rank order.
        suffix: Regular expression of word endings ignored when comparing words.

    Returns:
        Indexes into ``sources``.
    """
    ending = regex.compile(f"(?:{suffix})$") if suffix else None
    parent = list(range(len(sources)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    owner: dict[str, int] = {}
    for index, source in enumerate(sources):
        for word in _TERM_WORD.findall(source.casefold()):
            if ending is not None:
                word = ending.sub("", word)
            first = owner.setdefault(word, index)
            parent[root(index)] = root(first)
    groups: dict[int, list[int]] = {}
    for index in range(len(sources)):
        groups.setdefault(root(index), []).append(index)
    return [index for group in sorted(groups.values()) for index in group]


def _chunks(blocks: list[str], size: int, limit: int) -> list[str]:
    """Group blocks into chunks of about ``size`` characters, sampling at most ``limit``."""
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for text in blocks:
        if current and length + len(text) > size:
            chunks.append("\n\n".join(current))
            current, length = [], 0
        current.append(text)
        length += len(text)
    if current:
        chunks.append("\n\n".join(current))
    if len(chunks) <= limit:
        return chunks
    step = len(chunks) / limit
    return [chunks[int(index * step)] for index in range(limit)]


def _excerpt(blocks: list[str], size: int) -> str:
    """Return the first ``size`` characters of the book text."""
    return "\n\n".join(blocks)[:size]


def _lines(reply: str) -> list[str]:
    """Return the non-empty lines of a reply without list bullets."""
    lines = []
    for line in reply.splitlines():
        cleaned = _LIST_BULLET.sub("", line).strip()
        if cleaned and cleaned.upper() != _NONE_REPLY:
            lines.append(cleaned)
    return lines


def name_core(name: str, titles: frozenset[str]) -> frozenset[str]:
    """Return the folded words of a name without leading titles such as ``Mr.``."""
    words = [word.casefold() for word in _NAME_TOKEN.findall(name)]
    while words and words[0] in titles:
        words.pop(0)
    return frozenset(words)


def group_names(
    names: list[str], preferred: list[str], titles: frozenset[str]
) -> list[CharacterGroup]:
    """Group the names of the same character, keeping the order of first appearance.

    A name joins a group when its words, without titles, contain or are contained in
    the words of every name already in the group.

    Args:
        names: Character names, most frequent first.
        preferred: Names used for display when they are in a group.
        titles: Folded titles ignored when comparing names.

    Returns:
        Groups in the order of their first name.
    """
    groups: list[list[str]] = []
    cores: list[list[frozenset[str]]] = []
    for name in names:
        core = name_core(name, titles)
        if not core:
            continue
        for members, member_cores in zip(groups, cores, strict=True):
            if name in members:
                break
            if all(core <= other or other <= core for other in member_cores):
                members.append(name)
                member_cores.append(core)
                break
        else:
            groups.append([name])
            cores.append([core])
    result = []
    for members in groups:
        display = next((name for name in preferred if name in members), members[0])
        result.append(CharacterGroup(display, tuple(members)))
    return result


def parse_brief(reply: str, summary_chars: int) -> tuple[str, list[Character]]:
    """Parse a brief reply into its summary and characters."""
    summary = ""
    characters: list[Character] = []
    for line in _lines(reply):
        if line.upper().startswith(_SUMMARY_PREFIX):
            summary = line[len(_SUMMARY_PREFIX) :].strip()[:summary_chars]
        elif line.upper().startswith(_CHARACTER_PREFIX):
            fields = [
                part.strip() for part in line[len(_CHARACTER_PREFIX) :].split(_FIELD_SEPARATOR)
            ]
            if fields and fields[0]:
                characters.append(
                    Character(
                        name=fields[0],
                        gender=_GENDERS.get(fields[1].casefold(), _UNKNOWN)
                        if len(fields) > 1
                        else _UNKNOWN,
                        role=fields[2] if len(fields) > 2 else "",
                        age=_AGES.get(fields[3].casefold(), _UNKNOWN)
                        if len(fields) > 3
                        else _UNKNOWN,
                    )
                )
    return summary, characters


def parse_terms(reply: str) -> list[tuple[str, str]]:
    """Parse ``<kind> | <term>`` lines into ``(term, kind)`` pairs."""
    found = []
    for line in _lines(reply):
        if _FIELD_SEPARATOR not in line:
            continue
        kind, term = (part.strip() for part in line.split(_FIELD_SEPARATOR, 1))
        kind = kind.casefold()
        term = term.strip(_TERM_QUOTES)
        if kind in _KINDS and len(term) >= _MIN_TERM_CHARS and len(term.split()) <= _MAX_TERM_WORDS:
            found.append((term, kind))
    return found


def parse_translations(reply: str) -> dict[str, str]:
    """Parse ``<term> => <translation>`` lines keyed by the folded term."""
    found = {}
    for line in _lines(reply):
        if _TERM_SEPARATOR not in line:
            continue
        term, target = (part.strip().strip(_TERM_QUOTES) for part in line.split(_TERM_SEPARATOR, 1))
        if term and target:
            found[term.casefold()] = target
    return found


def parse_address(reply: str) -> list[Address]:
    """Parse ``<speaker> -> <listener> [| <first chapter>] | <self> | <other>`` lines."""
    found = []
    for line in _lines(reply):
        fields = [
            _LABEL.sub("", part.strip()).strip()
            for part in _ARROWS.sub(f" {_PAIR_SEPARATOR} ", line).split(_FIELD_SEPARATOR)
        ]
        from_chapter = 0
        if len(fields) == 4 and fields[1].isdecimal():
            from_chapter = int(fields[1])
            del fields[1]
        if len(fields) != 3 or _PAIR_SEPARATOR not in fields[0] or _BLANK in fields[1:]:
            continue
        speaker, listener = (part.strip() for part in fields[0].split(_PAIR_SEPARATOR, 1))
        if speaker and listener and fields[1] and fields[2]:
            found.append(Address(speaker, listener, fields[1], fields[2], from_chapter))
    return found


def address_changes(entries: list[Address]) -> list[Address]:
    """Return the forms of address of each pair as a chain of changes.

    The earliest entry of a speaker and listener applies from the start of the book,
    and a later entry is kept only when its words differ from the one before it.

    Args:
        entries: Parsed forms of address in reply order.

    Returns:
        Entries ordered by speaker, listener and first chapter.
    """
    chains: dict[tuple[str, str], dict[int, Address]] = {}
    for entry in entries:
        chains.setdefault((entry.speaker, entry.listener), {})[entry.from_chapter] = entry
    result: list[Address] = []
    for chain in chains.values():
        previous: Address | None = None
        for chapter in sorted(chain):
            entry = chain[chapter]
            if previous is None:
                entry = replace(entry, from_chapter=0)
            elif (entry.self_term, entry.other_term) == (
                previous.self_term,
                previous.other_term,
            ):
                continue
            result.append(entry)
            previous = entry
    return result


class WebResearcher:
    """Find and read web pages about a book through SearXNG."""

    def __init__(self, settings: ResearchSettings) -> None:
        """Create the researcher.

        Args:
            settings: Research settings.
        """
        self._settings = settings

    def _rank(self, url: str) -> int:
        """Return the preference rank of a URL's domain; lower is read first."""
        host = urlparse(url).hostname or ""
        for index, domain in enumerate(self._settings.preferred_domains):
            if host == domain or host.endswith(f".{domain}"):
                return index
        return len(self._settings.preferred_domains)

    def run(self, title: str, author: str, isbn: str = "") -> Research:
        """Search the web for a book and read the best pages.

        Results of the title search come before those of the ISBN search; network
        failures and pages that cannot be read are reported in the message.

        Args:
            title: Book title.
            author: Book author, may be empty.
            isbn: ISBN printed in the book, or ``""`` to search by title only.

        Returns:
            Page texts with their sources and an outcome message.
        """
        settings = self._settings
        queries = [settings.query.format(title=title, author=author).strip()]
        if isbn:
            queries.append(settings.isbn_query.format(isbn=isbn))
        with httpx.Client(
            timeout=settings.timeout_s,
            follow_redirects=True,
            headers={"User-Agent": settings.user_agent},
        ) as client:
            results: list[object] = []
            try:
                for query in queries:
                    response = client.get(
                        f"{settings.searxng_url.rstrip('/')}/search",
                        params={"q": query, "format": "json"},
                    )
                    response.raise_for_status()
                    results.extend(response.json().get("results", [])[: settings.max_results])
            except (httpx.HTTPError, ValueError) as exc:
                if not results:
                    return Research([], f"Không tra cứu được web: {exc}")
            seen: set[str] = set()
            candidates: list[dict[str, str]] = []
            for result in results:
                url = str(result.get("url", "")) if isinstance(result, dict) else ""
                if url.startswith("http") and url not in seen and isinstance(result, dict):
                    seen.add(url)
                    candidates.append(result)
            candidates.sort(key=lambda result: self._rank(result["url"]))
            pages: list[tuple[Source, str]] = []
            for result in candidates:
                if len(pages) >= settings.max_pages:
                    break
                text = self._read(client, result["url"])
                if text:
                    pages.append((Source(str(result.get("title", "")), result["url"]), text))
        if not pages:
            return Research([], "Không tìm thấy trang web nào về cuốn sách")
        return Research(pages, f"Đã đọc {len(pages)} trang web")

    def _read(self, client: httpx.Client, url: str) -> str:
        """Download a page and return its main text, empty when it cannot be read."""
        try:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                body = b""
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > self._settings.max_page_bytes:
                        return ""
        except httpx.HTTPError as exc:
            _log.info("Skipping %s: %s", url, exc)
            return ""
        text = trafilatura.extract(body.decode("utf-8", errors="replace")) or ""
        return text[: self._settings.page_chars]


_Item = TypeVar("_Item")


class Preparer:
    """Produce the brief, glossary, forms of address and style guide of a book."""

    def __init__(
        self,
        settings: PreparationSettings,
        source_lang: str,
        target_lang: str,
        concurrency: int,
        term_suffix: str,
    ) -> None:
        """Create the preparer.

        Args:
            settings: Preparation settings.
            source_lang: Source language name.
            target_lang: Target language name.
            concurrency: Independent requests of one step sent at the same time.
            term_suffix: Regex of word endings a term may carry in the text, or ``""``.
        """
        self._settings = settings
        self._suffix = term_suffix
        self._suffix_pattern = regex.compile(term_suffix) if term_suffix else None
        self._concurrency = concurrency
        self._lock = threading.Lock()
        self._prompts = settings.prompts
        self._source_lang = source_lang
        self._target_lang = target_lang
        self._skipped = 0
        self._stop_words = frozenset(word.casefold() for word in settings.term_stop_words)
        self._titles = frozenset(title.casefold() for title in settings.name_titles)

    def _is_stop_term(self, term: str, genre: Genre) -> bool:
        """Return whether a generated term is dropped.

        Placeholder words, descriptive phrases and, for genres that keep only
        capitalized terms, common nouns are dropped.
        """
        folded = term.casefold()
        return (
            folded in self._stop_words
            or term.startswith(self._settings.term_stop_prefixes)
            or (genre.value in self._settings.capitalized_term_genres and not term[:1].isupper())
        )

    def _ask(self, complete: Complete, system: str, user: str) -> str:
        """Send one request; a reply cut off at the output limit counts as empty."""
        try:
            return complete(system, user)
        except OutputTruncatedError as exc:
            _log.warning("Ignoring truncated preparation reply: %s", exc)
            with self._lock:
                self._skipped += 1
            return ""

    def _ask_all(
        self,
        complete: Complete,
        system: str,
        users: Sequence[str],
        progress: Callable[[], None],
    ) -> list[str]:
        """Send independent requests, ``concurrency`` at a time, calling ``progress``
        after each.

        Returns:
            Replies in the order of ``users``.
        """

        def ask(user: str) -> str:
            reply = self._ask(complete, system, user)
            progress()
            return reply

        with ThreadPoolExecutor(max_workers=self._concurrency) as pool:
            return list(pool.map(ask, users))

    def brief(
        self,
        complete: Complete,
        title: str,
        author: str,
        blocks: list[str],
        research: Research | None,
    ) -> Brief:
        """Write the summary and character list of a book.

        Args:
            complete: Chat completion function.
            title: Book title.
            author: Book author.
            blocks: Prose blocks of the book.
            research: Web pages, or ``None`` when research is off.

        Returns:
            Brief of the book.
        """
        pages = research.pages if research else []
        page_text = (
            "\n\n".join(
                f"[{index}] {source.title} ({source.url})\n<<<\n{text}\n>>>"
                for index, (source, text) in enumerate(pages, start=1)
            )
            or _NO_PAGES
        )
        excerpt = _excerpt(blocks, self._settings.excerpt_chars)
        user = self._prompts.brief_user.format(
            title=title,
            author=author or _UNKNOWN,
            source_lang=self._source_lang,
            excerpt=excerpt,
            pages=page_text,
        )
        reply = self._ask(complete, self._prompts.brief_system, user)
        summary, characters = parse_brief(reply, self._settings.summary_chars)
        if _HAN.search(summary) and not _HAN.search(excerpt):
            reply = self._ask(
                complete, self._prompts.brief_system, f"{user}\n\n{self._prompts.brief_retry}"
            )
            summary, characters = parse_brief(reply, self._settings.summary_chars)
        return Brief(summary, characters, [source for source, _text in pages])

    def terms(
        self,
        complete: Complete,
        genre: Genre,
        blocks: list[str],
        chapters: list[str],
        summary: str,
        excluded: set[str],
        emphasized: list[str],
        progress: Callable[[], None],
    ) -> list[Term]:
        """Extract, count and translate the glossary terms of a book.

        Terms come from the model reading text chunks and from the model choosing among
        the phrases the book emphasizes where they first occur. A term is kept when it
        occurs at least ``min_term_count`` times. Terms chosen among emphasized phrases
        rank first; within each group terms are ranked by the number of chapters they
        occur in, then by occurrences, and the first ``max_terms`` kept.

        Args:
            complete: Chat completion function.
            genre: Book genre.
            blocks: Prose blocks of the book.
            chapters: Prose text of each chapter.
            summary: Book summary sent with the translation requests.
            excluded: Folded source terms that already have a translation.
            emphasized: Phrases emphasized where they first occur.
            progress: Called after each request.

        Returns:
            Terms kept after counting, in rank order.
        """
        settings = self._settings
        kinds: dict[str, Counter[str]] = {}
        spelling: dict[str, str] = {}
        system = self._prompts.terms_system.format(
            genre_rules=self._prompts.terms_rules[genre.value]
        )
        replies = self._ask_all(
            complete,
            system,
            [self._prompts.terms_user.format(text=chunk) for chunk in self.chunks(blocks)],
            progress,
        )
        full_text = "\n".join(blocks)
        signalled = self._signalled_terms(complete, emphasized, full_text, summary, progress)
        found = [term for reply in replies for term in parse_terms(reply)]
        for term, kind in [*signalled, *found]:
            folded = term.casefold()
            if folded in excluded or self._is_stop_term(term, genre):
                continue
            kinds.setdefault(folded, Counter())[kind] += 1
            spelling.setdefault(folded, term)
        chosen = {term.casefold() for term, _kind in signalled}
        ranked: list[tuple[bool, int, int, str, str]] = []
        for folded, votes in kinds.items():
            source = spelling[folded]
            pattern = term_pattern(source, self._suffix)
            count = len(pattern.findall(full_text))
            spread = sum(1 for text in chapters if pattern.search(text))
            if count >= settings.min_term_count:
                kind = votes.most_common(1)[0][0]
                ranked.append((folded in chosen, spread, count, source, kind))
        ranked.sort(key=lambda row: (not row[0], -row[1], -row[2]))
        counted = [(source, kind, count) for _chosen, _spread, count, source, kind in ranked]
        counted = counted[: settings.max_terms]
        translations: dict[str, str] = {}
        rule = self._prompts.language_rules.get(self._source_lang)
        system = self._prompts.translate_system.format(
            source_lang=self._source_lang,
            target_lang=self._target_lang,
            language_rule=f"- {rule}\n" if rule else "",
        )
        users = [
            self._prompts.translate_user.format(
                summary=summary,
                terms="\n".join(
                    f"- {kind} | {source} | {self._example(full_text, source)}"
                    for source, kind, _count in counted[start : start + settings.term_batch]
                ),
            )
            for start in range(0, len(counted), settings.term_batch)
        ]
        for reply in self._ask_all(complete, system, users, progress):
            translations.update(parse_translations(reply))
        terms = [
            Term(source, kind, count, translations[source.casefold()])
            for source, kind, count in counted
            if source.casefold() in translations
        ]
        return self._review(complete, summary, terms, progress)

    def _review(
        self,
        complete: Complete,
        summary: str,
        terms: list[Term],
        progress: Callable[[], None],
    ) -> list[Term]:
        """Have the model review term translations for consistency and readability.

        Terms sharing a word are sent in the same request where possible, in batches of
        ``review_batch``. The model returns every term with its final translation, or
        ``review_drop`` for terms that are ordinary words; replies naming a term that
        was not sent, or giving no translation, change nothing.

        Args:
            complete: Chat completion function.
            summary: Book summary.
            terms: Translated terms in rank order.
            progress: Called after each request.

        Returns:
            The terms in the same order with reviewed translations, without the dropped
            terms.
        """
        drop = self._settings.review_drop
        system = self._prompts.review_system.format(drop=drop)
        batch = self._settings.review_batch
        order = related_order([term.source for term in terms], self._suffix)
        batches = [order[start : start + batch] for start in range(0, len(order), batch)]
        users = [
            self._prompts.review_user.format(
                summary=summary,
                terms="\n".join(
                    f"- {terms[index].kind} | {terms[index].source} => {terms[index].target}"
                    for index in indexes
                ),
            )
            for indexes in batches
        ]
        replies = self._ask_all(complete, system, users, progress)
        reviewed: list[Term | None] = list(terms)
        for indexes, reply in zip(batches, replies, strict=True):
            targets = parse_translations(reply)
            for index in indexes:
                target = targets.get(terms[index].source.casefold())
                if target == drop:
                    reviewed[index] = None
                elif target:
                    reviewed[index] = replace(terms[index], target=target)
        return [term for term in reviewed if term is not None]

    def review_batches(self) -> int:
        """Return the most requests sent to review term translations."""
        return -(-self._settings.max_terms // self._settings.review_batch)

    def _base_form(self, phrase: str, text: str) -> str:
        """Return a phrase without a word ending when the shorter form occurs in a text.

        Args:
            phrase: Phrase as written in the book.
            text: Prose text of the book.

        Returns:
            The phrase with its shortest ending matching ``term_suffix`` removed when the
            remainder occurs as a whole word; otherwise the phrase unchanged.
        """
        if self._suffix_pattern is None:
            return phrase
        for cut in range(1, _MAX_SUFFIX_CHARS + 1):
            stem = phrase[:-cut]
            if (
                len(stem) >= self._settings.signal_min_letters
                and self._suffix_pattern.fullmatch(phrase[-cut:]) is not None
                and term_pattern(stem).search(text) is not None
            ):
                return stem
        return phrase

    def _signalled_terms(
        self,
        complete: Complete,
        emphasized: list[str],
        text: str,
        summary: str,
        progress: Callable[[], None],
    ) -> list[tuple[str, str]]:
        """Ask the model which emphasized phrases are glossary terms.

        Phrases are reduced to their base form and sent with an example in batches of
        ``signal_batch``. Replies naming a phrase that was not sent are ignored.

        Args:
            complete: Chat completion function.
            emphasized: Phrases emphasized where they first occur.
            text: Prose text of the book.
            summary: Book summary.
            progress: Called after each request.

        Returns:
            ``(term, kind)`` pairs of the phrases chosen by the model.
        """
        settings = self._settings
        phrases: dict[str, str] = {}
        for phrase in emphasized:
            base = self._base_form(phrase, text)
            phrases.setdefault(base.casefold(), base)
        listed = list(phrases.values())
        users = [
            self._prompts.signals_user.format(
                summary=summary,
                phrases="\n".join(
                    f"- {phrase} | {self._example(text, phrase)}"
                    for phrase in listed[start : start + settings.signal_batch]
                ),
            )
            for start in range(0, len(listed), settings.signal_batch)
        ]
        chosen: list[tuple[str, str]] = []
        for reply in self._ask_all(complete, self._prompts.signals_system, users, progress):
            for term, kind in parse_terms(reply):
                phrase = phrases.get(term.casefold())
                if phrase is not None:
                    chosen.append((phrase, kind))
        return chosen

    def signal_batches(self, emphasized: list[str]) -> int:
        """Return the most requests sent to choose among emphasized phrases."""
        return -(-len(emphasized) // self._settings.signal_batch)

    def chunks(self, blocks: list[str]) -> list[str]:
        """Return the term extraction chunks of a book."""
        return _chunks(blocks, self._settings.chunk_chars, self._settings.max_chunks)

    def _example(self, text: str, term: str) -> str:
        """Return the sentence of the first occurrence of a term, shortened."""
        match = term_pattern(term, self._suffix).search(text)
        if match is None:
            return ""
        start = max(0, match.start() - self._settings.term_context_chars // 2)
        snippet = text[start : start + self._settings.term_context_chars]
        return _WHITESPACE.sub(" ", snippet).strip()

    def characters(self, brief: Brief, terms: list[Term]) -> list[CharacterGroup]:
        """Return the most frequent characters from the glossary and the brief.

        Names of one character are grouped; brief names are preferred for display.
        """
        names = [
            term.source
            for term in sorted(terms, key=lambda term: -term.count)
            if term.kind in _NAME_KINDS and term.source[:1].isupper()
        ]
        brief_names = [character.name for character in brief.characters]
        names.extend(name for name in brief_names if name not in names)
        groups = group_names(names, brief_names, self._titles)
        return groups[: self._settings.max_characters]

    def pairs(
        self, blocks: list[tuple[int, str]], groups: list[CharacterGroup]
    ) -> list[tuple[str, str, list[tuple[int, str]]]]:
        """Find character pairs that appear together near dialogue, with excerpts.

        Args:
            blocks: Prose blocks of the book with their chapter numbers.
            groups: Characters with their names.

        Returns:
            ``(first, second, excerpts)`` display names for the most frequent pairs;
            the ``evidence_per_pair`` excerpts are ``(chapter, text)`` windows spread
            evenly over the pair's windows in reading order.
        """
        settings = self._settings
        patterns = {
            group.name: [term_pattern(alias) for alias in group.aliases] for group in groups
        }

        def mentioned(text: str) -> set[str]:
            return {
                name
                for name, alias_patterns in patterns.items()
                if any(pattern.search(text) for pattern in alias_patterns)
            }

        def window(start: int) -> str:
            texts = (text for _chapter, text in blocks[start : start + settings.pair_window_blocks])
            return " ".join(texts)

        marks = set(settings.dialogue_marks)
        starts: dict[tuple[str, str], list[int]] = {}
        for start, (_chapter, text) in enumerate(blocks):
            joined = window(start)
            if not marks.intersection(joined):
                continue
            present = mentioned(text)
            if not present:
                continue
            for pair in combinations(sorted(present | mentioned(joined)), 2):
                starts.setdefault(pair, []).append(start)
        ranked = sorted(starts.items(), key=lambda row: -len(row[1]))[: settings.max_pairs]
        result = []
        for (first, second), found in ranked:
            count = min(settings.evidence_per_pair, len(found))
            picked = [
                found[(index * (len(found) - 1)) // max(count - 1, 1)] for index in range(count)
            ]
            excerpts = [
                (blocks[start][0], window(start)[: settings.evidence_chars])
                for start in dict.fromkeys(picked)
            ]
            result.append((first, second, excerpts))
        return result

    def address(
        self,
        complete: Complete,
        brief: Brief,
        groups: list[CharacterGroup],
        pairs: list[tuple[str, str, list[tuple[int, str]]]],
        progress: Callable[[], None],
    ) -> list[Address]:
        """Decide the forms of address of character pairs in both directions.

        The model may add an entry starting at a later chapter when a pair's forms of
        address change during the book.

        Args:
            complete: Chat completion function.
            brief: Book brief.
            groups: Characters with their names.
            pairs: Character pairs with ``(chapter, text)`` excerpts.
            progress: Called after each request.

        Returns:
            Forms of address between known characters, keyed by display names, as
            chains of changes (see ``address_changes``).
        """
        roles = {
            alias: character
            for character in brief.characters
            for group in groups
            if character.name in group.aliases
            for alias in group.aliases
        }
        characters = "\n".join(
            f"- {group.name}"
            + (
                f" ({roles[group.name].gender}, {roles[group.name].age}, {roles[group.name].role})"
                if group.name in roles
                else ""
            )
            for group in groups
        )
        known = {alias.casefold(): group.name for group in groups for alias in group.aliases}
        users: list[str] = []
        for start in range(0, len(pairs), self._settings.pair_batch):
            batch = pairs[start : start + self._settings.pair_batch]
            excerpts = "\n\n".join(
                f"{first} / {second}:\n"
                + "\n".join(
                    self._prompts.address_excerpt.format(chapter=chapter, text=excerpt)
                    for chapter, excerpt in pair_excerpts
                )
                for first, second, pair_excerpts in batch
            )
            lines = "\n".join(
                self._prompts.address_line.format(speaker=speaker, listener=listener, blank=_BLANK)
                for first, second, _excerpts in batch
                for speaker, listener in ((first, second), (second, first))
            )
            users.append(
                self._prompts.address_user.format(
                    summary=brief.summary, characters=characters, pairs=excerpts, lines=lines
                )
            )
        found: list[Address] = []
        for reply in self._ask_all(complete, self._prompts.address_system, users, progress):
            for entry in parse_address(reply):
                speaker = known.get(entry.speaker.casefold())
                listener = known.get(entry.listener.casefold())
                if speaker and listener and speaker != listener:
                    found.append(replace(entry, speaker=speaker, listener=listener))
        return address_changes(found)

    def style(self, complete: Complete, genre: Genre, blocks: list[str], summary: str) -> str:
        """Write the style guide of a book from evenly spaced excerpts."""
        settings = self._settings
        long_blocks = [text for text in blocks if len(text) >= settings.evidence_chars // 2]
        pool = long_blocks or blocks
        count = min(settings.style_samples, len(pool))
        samples = [pool[int(index * len(pool) / count)] for index in range(count)] if count else []
        text = "\n\n".join(f"<<<\n{sample[: settings.evidence_chars]}\n>>>" for sample in samples)
        reply = self._ask(
            complete,
            self._prompts.style_system,
            self._prompts.style_user.format(genre=genre.value, summary=summary, samples=text),
        )
        return "\n".join(_lines_keep_bullets(reply))[: settings.style_chars]

    def run(
        self,
        complete: Complete,
        document: BookDocument,
        title: str,
        author: str,
        genre: Genre,
        research: Research | None,
        cached_brief: Brief | None,
        excluded: set[str],
        kept: set[str],
        progress: Progress,
    ) -> Preparation:
        """Run every preparation step of a book.

        Args:
            complete: Chat completion function.
            document: Source IR of the book.
            title: Book title.
            author: Book author.
            genre: Book genre.
            research: Web research result, or ``None`` when research is off.
            cached_brief: Brief from an earlier research of the same book, used instead
                of writing a new one.
            excluded: Folded source terms that already have a manual translation.
            kept: Ids of blocks in sections kept in the source language.
            progress: Called with the finished and total requests after each request.

        Returns:
            Brief, terms, forms of address and style guide.
        """
        settings = self._settings
        blocks = text_blocks(document)
        emphasized = emphasized_phrases(
            document, kept, settings.signal_max_words, settings.signal_min_letters
        )
        emphasized.extend(
            defined_abbreviations(document, kept, frozenset(settings.abbreviation_skip_words))
        )
        chunk_count = len(self.chunks(blocks)) + self.signal_batches(emphasized)
        term_batches = -(-settings.max_terms // settings.term_batch) + self.review_batches()
        pair_batches = (
            -(-settings.max_pairs // settings.pair_batch) if genre == Genre.LITERARY else 0
        )
        total = 2 + chunk_count + term_batches + pair_batches
        done = 0

        def step() -> None:
            nonlocal done
            with self._lock:
                done = min(done + 1, total)
                progress(done, total)

        brief = cached_brief or self.brief(complete, title, author, blocks, research)
        step()
        terms = self.terms(
            complete,
            genre,
            blocks,
            chapter_texts(document),
            brief.summary,
            excluded,
            emphasized,
            step,
        )
        address: list[Address] = []
        if genre == Genre.LITERARY:
            groups = self.characters(brief, terms)
            address = self.address(
                complete, brief, groups, self.pairs(numbered_blocks(document), groups), step
            )
        style = self.style(complete, genre, blocks, brief.summary)
        progress(total, total)
        return Preparation(
            brief=brief,
            terms=terms,
            address=address,
            style=style,
            research_message=research.message if research else "",
            skipped_requests=self._skipped,
        )


def _lines_keep_bullets(reply: str) -> list[str]:
    """Return the non-empty lines of a reply, each starting with ``- ``."""
    return [
        f"- {_LIST_BULLET.sub('', line).strip()}" for line in reply.splitlines() if line.strip()
    ]
