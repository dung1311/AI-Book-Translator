"""Parsing of table HTML returned by the vision-language model."""

import pytest

from abt_extraction.tables.html_table import InvalidTableHtmlError, parse_table_html


def test_parses_header_body_and_spans() -> None:
    rows = parse_table_html(
        "```html\n<table><thead><tr><th>Name</th><th>Value</th></tr></thead>"
        "<tbody><tr><td rowspan='2'>a<br>b</td><td>1</td></tr><tr><td>2</td></tr>"
        "</tbody></table>\n```"
    )
    assert [[cell.text for cell in row] for row in rows] == [["Name", "Value"], ["a b", "1"], ["2"]]
    assert rows[0][0].header
    assert not rows[1][0].header
    assert rows[1][0].row_span == 2


@pytest.mark.parametrize(
    "reply",
    [
        "<p>no table</p>",
        "<table><tr><td>1</td></tr></table><table><tr><td>2</td></tr></table>",
        "<table><tr><td>1</td><td>2</td></tr><tr><td>3</td></tr></table>",
        "<table><tr><td colspan='0'>1</td></tr></table>",
        "<table><tr><td><table></table></td></tr></table>",
    ],
)
def test_rejects_invalid_tables(reply: str) -> None:
    with pytest.raises(InvalidTableHtmlError):
        parse_table_html(reply)
