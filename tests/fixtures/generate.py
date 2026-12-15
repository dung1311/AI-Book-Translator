"""Generate the extraction fixture PDFs and their ground truth.

Reads ``fixtures.yaml`` and the content files in ``sources/``, renders each fixture
with WeasyPrint (or rasterises another fixture for scan fixtures) and writes
``pdfs/<name>.pdf`` and ``ground_truth/<name>.json`` next to this file.

Usage: ``python generate.py [fixture name ...]``; without names every fixture is built.
"""

import html
import io
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

import numpy
import pymupdf
import yaml
from PIL import Image
from weasyprint import HTML

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / "sources"
PDFS = ROOT / "pdfs"
TRUTH = ROOT / "ground_truth"
SEED = 20261215

_EMPHASIS = re.compile(r"_([^_]+)_")
_NOTE_REF = re.compile(r"\[(\d+)\]")
_HEADING_TAGS = {"chapter": "h1", "section": "h2", "heading": "h3"}
_FIGURES = {
    "paths": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200"
 width="320" height="200">
<line x1="40" y1="20" x2="40" y2="180" stroke="black" stroke-width="2"/>
<path d="M 40 20 Q 40 180 280 180" fill="none" stroke="black" stroke-width="2"
 stroke-dasharray="6 4"/>
<line x1="20" y1="180" x2="300" y2="180" stroke="gray" stroke-width="1"/>
</svg>""",
}


def plain(text: str) -> str:
    """Return the reading text of a source string without emphasis and note markers.

    Args:
        text: Source text with ``_emphasis_`` and ``[n]`` note references.

    Returns:
        The text as a reader sees it, without note numbers.
    """
    return _NOTE_REF.sub("", _EMPHASIS.sub(r"\1", text))


def emphasis_html(text: str) -> str:
    """Escape a source string and convert ``_emphasis_`` to ``<em>``.

    Args:
        text: Source text.

    Returns:
        HTML text.
    """
    return _EMPHASIS.sub(r"<em>\1</em>", html.escape(text, quote=False))


def inline_html(text: str, notes: dict[str, str]) -> str:
    """Convert a source string to inline HTML with emphasis and footnotes.

    Args:
        text: Source text.
        notes: Footnote text per note number.

    Returns:
        HTML where ``[n]`` becomes a WeasyPrint footnote holding note ``n``.
    """
    return _NOTE_REF.sub(
        lambda match: f'<span class="footnote">{emphasis_html(notes[match.group(1)])}</span>',
        emphasis_html(text),
    )


def body_html(source: dict[str, Any]) -> str:
    """Build the HTML body of a source.

    Args:
        source: Content file with ``blocks`` and optional ``notes``.

    Returns:
        HTML of every block in order.
    """
    notes: dict[str, str] = source.get("notes", {})
    parts: list[str] = []
    open_list: str | None = None
    for block in source["blocks"]:
        kind = block["type"]
        list_kind = block.get("list") if kind == "list_item" else None
        if open_list and list_kind != open_list:
            parts.append("</ol>" if open_list == "ordered" else "</ul>")
            open_list = None
        if list_kind and open_list is None:
            parts.append("<ol>" if list_kind == "ordered" else "<ul>")
            open_list = list_kind
        if kind in _HEADING_TAGS:
            tag = _HEADING_TAGS[kind]
            parts.append(f"<{tag}>{html.escape(block['text'])}</{tag}>")
        elif kind == "paragraph":
            parts.append(f"<p>{inline_html(block['text'], notes)}</p>")
        elif kind == "list_item":
            parts.append(f"<li>{inline_html(block['text'], notes)}</li>")
        elif kind == "equation":
            parts.append(f'<div class="equation">{html.escape(block["text"])}</div>')
        elif kind == "table":
            rows = block["rows"]
            head = "".join(f"<th>{html.escape(cell)}</th>" for cell in rows[0])
            body = "".join(
                "<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>"
                for row in rows[1:]
            )
            parts.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
        elif kind == "figure":
            parts.append(f'<div class="figure">{_FIGURES[block["svg"]]}</div>')
        elif kind == "caption":
            parts.append(f'<p class="caption">{html.escape(block["text"])}</p>')
        else:
            raise ValueError(f"Unknown block type {kind}")
    if open_list:
        parts.append("</ol>" if open_list == "ordered" else "</ul>")
    return "\n".join(parts)


def stylesheet(fixture: dict[str, Any], title: str) -> str:
    """Build the CSS of a fixture.

    Args:
        fixture: Fixture settings.
        title: Book title shown in the running header.

    Returns:
        CSS text.
    """
    columns = fixture["columns"]
    hyphens = "auto" if fixture["hyphenate"] else "manual"
    return f"""
@page {{
  size: {fixture["page"]};
  margin: 18mm 15mm 18mm 15mm;
  @top-center {{ content: "{title}"; font: italic 8pt serif; color: #444; }}
  @bottom-center {{ content: counter(page); font: 8pt serif; }}
}}
@page :first {{ @top-center {{ content: none; }} }}
body {{ font-family: "DejaVu Serif", serif; font-size: {fixture["font_pt"]}pt; line-height: 1.4;
  text-align: justify; hyphens: {hyphens}; column-count: {columns}; column-gap: 8mm; }}
h1 {{ font-size: 1.6em; text-align: left; break-before: page; column-span: all; margin: 0 0 1em; }}
h1:first-child {{ break-before: auto; }}
h2 {{ font-size: 1.2em; text-align: left; margin: 1.2em 0 0.6em; break-after: avoid; }}
p {{ margin: 0; text-indent: 1.2em; orphans: 2; widows: 2; }}
h1 + p, h2 + p, p.caption + p, table + p, ol + p, ul + p, .equation + p, .figure + p {{
  text-indent: 0; }}
p.caption {{ font-size: 0.85em; text-indent: 0; text-align: center; margin: 0.4em 0 1em; }}
.equation {{ font-style: italic; text-align: center; margin: 0.8em 0; }}
.figure {{ text-align: center; margin: 1em 0 0; break-inside: avoid; }}
.figure svg {{ width: 60%; height: auto; }}
table {{ border-collapse: collapse; margin: 1em auto 0; font-size: 0.9em; break-inside: avoid; }}
th, td {{ border: 0.5pt solid black; padding: 2pt 6pt; text-align: center; }}
ol, ul {{ margin: 0.5em 0 0.8em 1.5em; padding: 0; }}
li {{ margin: 0.2em 0; }}
.footnote {{ float: footnote; font-size: 0.8em; text-indent: 0; text-align: left; }}
::footnote-call {{ font-size: 0.7em; vertical-align: super; }}
::footnote-marker {{ content: counter(footnote) ". "; }}
"""


def ground_truth(fixture: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    """Build the ground truth of a fixture.

    Args:
        fixture: Fixture settings.
        source: Content file.

    Returns:
        JSON-ready ground truth: body blocks in reading order, footnote texts and the
        running header and footer texts that must not appear in the body.
    """
    blocks = [
        {
            "type": block["type"],
            "text": plain(block.get("text", "")) if block["type"] != "equation" else "",
        }
        for block in source["blocks"]
    ]
    refs = [ref for block in source["blocks"] for ref in _NOTE_REF.findall(block.get("text", ""))]
    notes = source.get("notes", {})
    return {
        "fixture": fixture["name"],
        "pdf": f"pdfs/{fixture['name']}.pdf",
        "source": source["source"],
        "scan": "scan" in fixture,
        "blocks": blocks,
        "footnotes": [plain(notes[ref]) for ref in refs],
        "furniture": [source["title"]],
    }


def render(fixture: dict[str, Any], source: dict[str, Any]) -> bytes:
    """Render a text fixture to PDF bytes.

    Args:
        fixture: Fixture settings.
        source: Content file.

    Returns:
        PDF bytes.
    """
    document = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{html.escape(source["title"])}</title>
<style>{stylesheet(fixture, source["title"])}</style></head>
<body>{body_html(source)}</body></html>"""
    return HTML(string=document).write_pdf()


def scan(pdf: bytes, settings: dict[str, Any]) -> bytes:
    """Rasterise a PDF into a noisy, slightly rotated image-only PDF.

    Args:
        pdf: Source PDF bytes.
        settings: ``dpi``, ``rotate_deg``, ``noise_sigma`` and ``jpeg_quality``.

    Returns:
        PDF bytes with one grayscale image per page and no text layer.
    """
    rng = numpy.random.default_rng(SEED)
    random.seed(SEED)
    source = pymupdf.open(stream=pdf, filetype="pdf")
    out = pymupdf.open()
    for page in source:
        pixmap = page.get_pixmap(dpi=settings["dpi"], colorspace=pymupdf.csGRAY)
        image = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
        angle = settings["rotate_deg"] * random.choice((-1, 1))
        image = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=255)
        pixels = numpy.asarray(image, dtype=numpy.float32)
        pixels += rng.normal(0.0, settings["noise_sigma"], pixels.shape)
        image = Image.fromarray(numpy.clip(pixels, 0, 255).astype(numpy.uint8))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=settings["jpeg_quality"])
        target = out.new_page(width=page.rect.width, height=page.rect.height)
        target.insert_image(target.rect, stream=buffer.getvalue())
    return out.tobytes(garbage=4, deflate=True)


def main(names: list[str]) -> None:
    """Build the selected fixtures, or all of them.

    Args:
        names: Fixture names to build; empty for all.
    """
    config = yaml.safe_load((ROOT / "fixtures.yaml").read_text(encoding="utf-8"))
    fixtures = {fixture["name"]: fixture for fixture in config["fixtures"]}
    PDFS.mkdir(exist_ok=True)
    TRUTH.mkdir(exist_ok=True)
    for name in names or list(fixtures):
        fixture = fixtures[name]
        source = json.loads((SOURCES / f"{fixture['source']}.json").read_text(encoding="utf-8"))
        if "scan" in fixture:
            original = fixtures[fixture["scan"]["of"]]
            pdf = scan(render(original, source), fixture["scan"])
        else:
            pdf = render(fixture, source)
        (PDFS / f"{name}.pdf").write_bytes(pdf)
        truth = ground_truth(fixture, source)
        (TRUTH / f"{name}.json").write_text(
            json.dumps(truth, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        pages = pymupdf.open(stream=pdf, filetype="pdf").page_count
        notes = len(truth["footnotes"])
        print(f"{name}: {pages} pages, {len(truth['blocks'])} blocks, {notes} footnotes")


if __name__ == "__main__":
    main(sys.argv[1:])
