"""Check the forms of address of a translated book chapter by chapter with a model."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

import regex

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.translation import (
    AddressEntry,
    RenderBlock,
    RenderDocument,
    TranslationStatus,
)
from abt_library.settings import AddressCheckSettings
from abt_translation.errors import OutputTruncatedError
from abt_translation.prompts import plain_text, select_address, term_pattern

ADDRESS_REASON = "address: "

_log = logging.getLogger(__name__)

Complete = Callable[[str, str], str]


_REPLY_LINE = regex.compile(
    r"^\W*\[?(?P<id>[^\s|\]]+)\]?\s*\|\s*(?P<speaker>[^|]+?)\s*(?:->|\u2192|=>)\s*(?P<listener>[^|]+?)"
    r"\s*\|\s*(?P<slot>[\p{L} ]+?)\s*\|\s*[\"“”']?(?P<used>[^|\"“”']+?)[\"“”']?\s*(?:\|.*)?$"
)
_NEXT_WORD = regex.compile(r"\s*(\p{L}+)")


@dataclass(frozen=True)
class _Passage:
    """A translated dialogue passage to check.

    Attributes:
        block_id: Block identifier.
        chapter: Chapter number of the block.
        source: Plain source text.
        translation: Plain translated text.
    """

    block_id: str
    chapter: int
    source: str
    translation: str


def _passages(document: RenderDocument, marks: str) -> list[_Passage]:
    """Return the translated prose blocks holding dialogue, with chapter numbers.

    Args:
        document: Render IR of the book.
        marks: Characters that mark dialogue.

    Returns:
        Passages in reading order; chapters count the non-empty chapter headings
        before or at a block.
    """
    passages: list[_Passage] = []
    chapter = 0
    dialogue = set(marks)
    for block in document.blocks:
        source = plain_text(block.text).strip()
        if block.type == BlockType.CHAPTER and source:
            chapter += 1
        translation = block.translation
        if (
            block.type == BlockType.PARAGRAPH
            and translation.status == TranslationStatus.TRANSLATED
            and translation.text
            and dialogue.intersection(source)
        ):
            passages.append(
                _Passage(block.id, chapter, source, plain_text(translation.text).strip())
            )
    return passages


def quoted_text(text: str, marks: str) -> str:
    """Return the parts of a text between dialogue marks, joined by newlines.

    Every mark toggles between narration and dialogue.
    """
    parts: list[str] = []
    inside = False
    start = 0
    for index, char in enumerate(text):
        if char in marks:
            if inside:
                parts.append(text[start:index])
            inside = not inside
            start = index + 1
    return "\n".join(parts)


def used_in_dialogue(text: str, word: str, marks: str, third_person: set[str]) -> bool:
    """Return whether a word is said in the dialogue of a text as a first or second person.

    Args:
        text: Translated text.
        word: Word to find, compared case-insensitively as a whole word.
        marks: Characters that mark dialogue.
        third_person: Words that turn a preceding word into a third-person reference.

    Returns:
        Whether the word occurs between dialogue marks followed neither by a
        ``third_person`` word nor by a capitalized word (a title before a name).
    """
    dialogue = quoted_text(text, marks)
    pattern = regex.compile(rf"(?<!\p{{L}}){regex.escape(word)}(?!\p{{L}})", regex.IGNORECASE)
    for match in pattern.finditer(dialogue):
        following = _NEXT_WORD.match(dialogue, match.end())
        if following is None or (
            following[1].casefold() not in third_person and not following[1][0].isupper()
        ):
            return True
    return False


@dataclass(frozen=True)
class Flag:
    """A word of address reported by the model.

    Attributes:
        block_id: Block identifier.
        speaker: Speaking character as written by the model.
        listener: Character spoken to as written by the model.
        own: Whether the word refers to the speaker; otherwise to the listener.
        used: Word used in the translation.
    """

    block_id: str
    speaker: str
    listener: str
    own: bool
    used: str


def parse_flags(reply: str, ids: set[str], self_slot: str) -> list[Flag]:
    """Parse ``<id> | <speaker> -> <listener> | <slot> | <word>`` lines of a reply.

    Args:
        reply: Model reply.
        ids: Block ids sent in the request; other ids are ignored.
        self_slot: Slot name of a word for the speaker; any other slot is a word for
            the listener.

    Returns:
        Reported words in reply order.
    """
    flags: list[Flag] = []
    for line in reply.splitlines():
        match = _REPLY_LINE.match(line.strip())
        if match and match["id"] in ids:
            flags.append(
                Flag(
                    block_id=match["id"],
                    speaker=match["speaker"].strip(),
                    listener=match["listener"].strip(),
                    own=match["slot"].strip().casefold() == self_slot.casefold(),
                    used=match["used"].strip(),
                )
            )
    return flags


def _same_character(written: str, name: str) -> bool:
    """Return whether a name written by the model refers to a character name."""
    first, second = written.casefold(), name.casefold()
    return (
        first == second
        or term_pattern(first).search(second) is not None
        or (term_pattern(second).search(first) is not None)
    )


def matching_rule(flag: Flag, rules: list[AddressEntry]) -> AddressEntry | None:
    """Return the only rule whose speaker and listener match a flag, or ``None``."""
    found = [
        rule
        for rule in rules
        if _same_character(flag.speaker, rule.speaker)
        and _same_character(flag.listener, rule.listener)
    ]
    return found[0] if len(found) == 1 else None


class AddressChecker:
    """Find translated dialogue whose forms of address contradict the book's table.

    Attributes:
        skipped: Requests whose reply was cut off at the output limit and ignored.
    """

    def __init__(self, settings: AddressCheckSettings, dialogue_marks: str) -> None:
        """Create a checker.

        Args:
            settings: Address check settings.
            dialogue_marks: Characters that mark dialogue.
        """
        self._settings = settings
        self._marks = dialogue_marks
        self.skipped = 0

    def check(
        self,
        complete: Complete,
        document: RenderDocument,
        entries: list[AddressEntry],
    ) -> dict[str, str]:
        """Check every chapter's dialogue against the forms of address in force.

        A passage is sent when its source names a speaker or listener of an entry in
        force in its chapter; passages of one chapter are sent ``blocks_per_request``
        at a time with the entries naming their characters.

        Args:
            complete: Chat completion function taking the system and user messages.
            document: Render IR of the book.
            entries: Forms of address of the book.

        Returns:
            Reason per flagged block id.
        """
        settings = self._settings
        prompts = settings.prompts
        chapters: dict[int, list[_Passage]] = {}
        for passage in _passages(document, self._marks):
            chapters.setdefault(passage.chapter, []).append(passage)
        flags: dict[str, str] = {}
        for chapter, passages in chapters.items():
            named = [
                passage
                for passage in passages
                if select_address(entries, [passage.source], 1, chapter)
            ]
            texts = {passage.block_id: passage.translation for passage in named}
            for start in range(0, len(named), settings.blocks_per_request):
                group = named[start : start + settings.blocks_per_request]
                rules = select_address(
                    entries,
                    [passage.source for passage in group],
                    settings.max_rules,
                    chapter,
                )
                user = prompts.user.format(
                    rules="\n".join(
                        prompts.rule.format(
                            speaker=entry.speaker,
                            listener=entry.listener,
                            self_term=entry.self_term,
                            other_term=entry.other_term,
                        )
                        for entry in rules
                    ),
                    passages="\n\n".join(
                        prompts.passage.format(
                            id=passage.block_id,
                            source=passage.source[: settings.passage_chars],
                            translation=passage.translation[: settings.passage_chars],
                        )
                        for passage in group
                    ),
                )
                try:
                    reply = complete(prompts.system, user)
                except OutputTruncatedError as exc:
                    _log.warning("Ignoring truncated address check reply: %s", exc)
                    self.skipped += 1
                    continue
                ids = {passage.block_id for passage in group}
                for flag in parse_flags(reply, ids, prompts.self_slot):
                    rule = matching_rule(flag, rules)
                    if rule is None:
                        continue
                    agreed = rule.self_term if flag.own else rule.other_term
                    if self._confirmed(flag.used, agreed, texts[flag.block_id]):
                        flags[flag.block_id] = prompts.reason.format(
                            speaker=rule.speaker,
                            listener=rule.listener,
                            used=flag.used,
                            agreed=agreed,
                        )[: settings.reason_chars]
        return flags

    def _confirmed(self, used: str, agreed: str, translation: str) -> bool:
        """Return whether a reported word differs from the agreed one and is said.

        Args:
            used: Word used in the translation.
            agreed: Word of the rule for the same speaker, listener and role.
            translation: Translated text of the block.

        Returns:
            Whether the words differ, ``used`` does not start with a plural prefix and
            is said in the translation's dialogue (see ``used_in_dialogue``).
        """
        first = used.split()[0].casefold() if used.split() else ""
        plural = {prefix.casefold() for prefix in self._settings.plural_prefixes}
        return (
            used.casefold() != agreed.casefold()
            and first not in plural
            and used_in_dialogue(
                translation,
                used,
                self._marks,
                {word.casefold() for word in self._settings.third_person_words},
            )
        )


def apply_flags(
    document: RenderDocument, checked: RenderDocument, flags: dict[str, str]
) -> RenderDocument:
    """Replace the address review reasons of the blocks of a checked render IR.

    Args:
        document: Current render IR.
        checked: Render IR that was checked.
        flags: Reason per flagged block id.

    Returns:
        Render IR whose blocks with the same translated text as in ``checked`` carry
        only the new address reasons; other blocks are unchanged.
    """
    texts = {block.id: block.translation.text for block in checked.blocks}
    blocks: list[RenderBlock] = []
    for block in document.blocks:
        translation = block.translation
        if block.id in texts and texts[block.id] == translation.text:
            review = [
                reason for reason in translation.review if not reason.startswith(ADDRESS_REASON)
            ]
            if block.id in flags:
                review.append(ADDRESS_REASON + flags[block.id])
            if review != translation.review:
                block = block.model_copy(
                    update={"translation": translation.model_copy(update={"review": review})}
                )
        blocks.append(block)
    return document.model_copy(update={"blocks": blocks})
