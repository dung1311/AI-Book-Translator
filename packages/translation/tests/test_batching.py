"""Translation items: restoring placeholders, code and capitals."""

from abt_contracts.ir.book import BlockType, StyleMark
from abt_translation.batching import Item, collect_items, ease_capitals, mask_latex
from tests.builders import make_block

_TYPES = {BlockType.PARAGRAPH, BlockType.CHAPTER}


def test_code_text_is_restored_verbatim() -> None:
    block = make_block(1, "Run <m1>git commit</m1> now.", marks={"m1": StyleMark(kind="code")})
    [item] = collect_items([block], _TYPES, 2)
    assert item.verbatim == (("m1", "git commit"),)
    assert item.restore("Chạy <m1>git cam kết</m1> ngay.") == "Chạy <m1>git commit</m1> ngay."


def test_code_only_paragraph_is_not_translated() -> None:
    code = make_block(1, "<m1>$ git status</m1>", marks={"m1": StyleMark(kind="code")})
    chapter = make_block(2, "<m1>main()</m1>", BlockType.CHAPTER, {"m1": StyleMark(kind="code")})
    items = collect_items([code, chapter], _TYPES, 2)
    assert [item.block_id for item in items] == [chapter.id]
    assert items[0].chapter == 1


def test_capitals_are_eased_and_restored() -> None:
    eased, names = ease_capitals("THE STRANGE CASE", 2)
    assert eased == "The Strange Case"
    item = Item(id="b", block_id="b", cell=None, text=eased, capitals=names)
    assert item.restore("Vụ án kỳ lạ") == "VỤ ÁN KỲ LẠ"


def test_latex_is_masked_and_restored() -> None:
    masked, segments = mask_latex("Ratio $\\frac{a}{b}$ of $x$")
    assert masked == "Ratio <x1/> of <x2/>"
    item = Item(id="c", block_id="c", cell=(0, 0), text=masked, masked=segments)
    assert item.restore("Tỉ lệ <x1/> của <x2/>") == "Tỉ lệ $\\frac{a}{b}$ của $x$"
