"""HTML generation from a render IR."""

from html import escape

import regex

from abt_contracts.ir.book import (
    BlockType,
    FootnoteRefMark,
    LinkMark,
    Mark,
    MathMark,
    StyleMark,
    TableContent,
)
from abt_contracts.ir.rendering import RenderSettings
from abt_contracts.ir.translation import RenderBlock, RenderDocument, TranslationStatus
from abt_rendering.crops import PdfCropper
from abt_rendering.errors import RenderInputError
from abt_rendering.layout import figure_rows
from abt_rendering.tex import text_html

_PLACEHOLDER = regex.compile(r"<(/?)([A-Za-z][A-Za-z0-9_]*)(/?)>")
_STYLE_TAGS = {"italic": "em", "bold": "strong", "code": "code"}
_SKIPPED_TYPES = frozenset(
    {BlockType.PAGE_HEADER, BlockType.PAGE_FOOTER, BlockType.LIST, BlockType.TOC}
)
_IMAGE_TYPES = frozenset({BlockType.FIGURE, BlockType.EQUATION})
_HEADING_TAGS = {BlockType.CHAPTER: "h1", BlockType.SECTION: "h2", BlockType.HEADING: "h3"}
_CHAPTER_SECTION_OPEN = '<section class="chapter">'
_CHAPTER_SECTION_CLOSE = "</section>"
_RUNNING_SEPARATOR = " | "
_ROW_WIDTH_SLACK = 1.01
_HEADING_HTML = regex.compile(r'<(h[123])[^>]* id="([^"]+)">(.*?)</\1>', regex.DOTALL)
_TAG_HTML = regex.compile(r"<[^>]+>")


def heading_anchor(block_id: str) -> str:
    """Return the HTML id of a rendered heading block."""
    return f"h-{block_id}"


def block_marker(block_id: str) -> str:
    """Return the HTML comment placed before a rendered block of the book page."""
    return f"<!--block:{escape(block_id)}-->"


def _chapter_openers(rows: list[list[RenderBlock]]) -> set[int]:
    """Return the indices of the rows that start a chapter.

    A chapter starts at its chapter heading, or at the figure rows right before the
    heading that lie on the heading's source page or the page before it.

    Args:
        rows: Block rows in reading order.

    Returns:
        Row indices.
    """
    openers: set[int] = set()
    for index, row in enumerate(rows):
        if row[0].type != BlockType.CHAPTER:
            continue
        page = row[0].layout.boxes[0].page
        start = index
        while (
            start > 0
            and start - 1 not in openers
            and all(block.type == BlockType.FIGURE for block in rows[start - 1])
            and rows[start - 1][0].layout.boxes[-1].page >= page - 1
        ):
            start -= 1
        openers.add(start)
    return openers


def _font_stack(families: list[str], generic: str) -> str:
    """Return a CSS font-family value."""
    return ", ".join([*(f'"{family}"' for family in families), generic])


class HtmlBuilder:
    """Build the translated book and the review page as HTML documents."""

    def __init__(self, settings: RenderSettings, cropper: PdfCropper) -> None:
        """Create a builder.

        Args:
            settings: Render settings.
            cropper: Cropper of the source PDF.
        """
        self._settings = settings
        self._cropper = cropper
        self._list_bullet = regex.compile(settings.list_bullet)
        self._list_number = regex.compile(settings.list_number)
        self._attribution = regex.compile(settings.attribution)

    def _css(self) -> str:
        """Return the stylesheet of the generated pages."""
        s = self._settings
        return f"""
@page {{ size: {s.page.size}; margin: {s.page.margin};
  @footnote {{ border-top: 0.5pt solid #999; padding-top: 0.3em; }} }}
html {{ font-family: {_font_stack(s.fonts.body, "serif")}; font-size: {s.text.font_size_pt}pt;
  line-height: {s.text.line_height}; color: #1a1a1a; background: #fff; }}
body {{ max-width: 46em; margin: 0 auto; padding: 0 1em; }}
h1, h2, h3 {{ font-family: {_font_stack(s.fonts.heading, "sans-serif")}; line-height: 1.25;
  break-after: avoid; margin: 1.4em 0 0.5em; }}
h1 {{ font-size: 1.6em; }} h2 {{ font-size: 1.3em; }} h3 {{ font-size: 1.1em; }}
section.chapter {{ page: chapter; break-before: page; }}
section.chapter > h1:first-child {{ margin-top: 0; }}
p {{ margin: 0 0 0.6em; text-align: justify; orphans: 2; widows: 2; }}
li {{ margin: 0 0 0.3em; }}
li.numbered {{ list-style: none; }}
p.attribution {{ break-before: avoid; }}
pre, code {{ font-family: {_font_stack(s.fonts.mono, "monospace")}; font-size: 0.85em; }}
pre {{ white-space: pre-wrap; background: #f5f5f5; padding: 0.5em; }}
figure {{ margin: 1em 0; text-align: center; break-inside: avoid; }}
figure img {{ max-width: 100%; }}
.figure-row {{ margin: 1em 0; text-align: center; break-inside: avoid; }}
.figure-row figure {{ display: inline-block; vertical-align: middle; margin-top: 0;
  margin-bottom: 0; }}
.figure-row figure img {{ height: auto; }}
.equation {{ text-align: center; margin: 0.6em 0; }}
.equation img {{ max-width: 100%; }}
img.math {{ vertical-align: middle; }}
.tex {{ white-space: nowrap; }}
.tex sup, .tex sub {{ font-size: 0.75em; line-height: 0; }}
.caption {{ font-size: 0.9em; color: #333; text-align: center; }}
.footnote {{ font-size: 0.85em; color: #333; float: footnote; footnote-display: block;
  margin: 0 0 0.2em; text-align: left; }}
::footnote-call {{ content: none; }}
::footnote-marker {{ content: none; }}
.toc {{ break-after: page; }}
.toc h1 {{ margin-top: 0; }}
.toc ol {{ list-style: none; padding: 0; margin: 0; }}
.toc li {{ margin: 0.25em 0; }}
.toc li.level-2 {{ padding-left: 1.5em; }}
.toc li.level-3 {{ padding-left: 3em; }}
.toc a {{ color: inherit; text-decoration: none; }}
.toc a::after {{ content: leader('.') target-counter(attr(href), page); }}
table {{ border-collapse: collapse; margin: 0.8em auto; font-size: 0.9em; break-inside: avoid; }}
td, th {{ border: 1px solid #999; padding: 0.2em 0.45em; vertical-align: top;
  overflow-wrap: anywhere; }}
th {{ background: #eee; }}
.untranslated {{ border-left: 3px solid #c0392b; padding-left: 0.6em; color: #555; }}
.untranslated .label {{ font-family: {_font_stack(s.fonts.heading, "sans-serif")};
  font-size: 0.75em; color: #c0392b; display: block; }}
table.review {{ width: 100%; font-size: 0.85em; }}
table.review td {{ width: 45%; }} table.review td.meta {{ width: 10%; color: #666; }}
tr.failed td {{ background: #fdecea; }} tr.flagged td {{ background: #fff8e1; }}
"""

    def _math_html(self, mark: MathMark) -> str:
        """Return inline images of a formula cropped from the source PDF."""
        settings = self._settings
        images: list[str] = []
        for crop in self._cropper.crop(mark.boxes, settings.inline_math_padding_pt):
            height = crop.height_pt * settings.inline_math_scale
            images.append(
                f'<img class="math" src="{crop.data_url}" alt="{escape(mark.source)}" '
                f'style="height: {height:.2f}pt">'
            )
        return "".join(images)

    def _open_tag(self, mark: Mark) -> tuple[str, str]:
        """Return the opening and closing HTML of a paired mark.

        Args:
            mark: Style or link mark.

        Returns:
            ``(opening, closing)`` HTML.
        """
        if isinstance(mark, StyleMark):
            tag = _STYLE_TAGS[mark.kind]
            return f"<{tag}>", f"</{tag}>"
        if isinstance(mark, LinkMark) and mark.href is not None:
            return f'<a href="{escape(mark.href)}">', "</a>"
        return '<span class="xref">', "</span>"

    def inline(self, text: str, marks: dict[str, Mark]) -> str:
        """Convert text with placeholders into HTML.

        Tag-shaped tokens that are not placeholders of ``marks`` are escaped as text.

        Args:
            text: Text with placeholders.
            marks: Mark per placeholder name.

        Returns:
            HTML fragment.

        Raises:
            RenderInputError: If a closing placeholder has no matching opening tag.
        """
        parts: list[str] = []
        closing: dict[str, str] = {}
        position = 0
        for match in _PLACEHOLDER.finditer(text):
            is_closing, name, self_closing = match.groups()
            mark = marks.get(name)
            if mark is None:
                continue
            parts.append(escape(text[position : match.start()]))
            position = match.end()
            if self_closing:
                if isinstance(mark, MathMark):
                    parts.append(self._math_html(mark))
                elif isinstance(mark, FootnoteRefMark):
                    parts.append(f'<sup class="fnref">{escape(mark.label)}</sup>')
            elif is_closing:
                if name not in closing:
                    raise RenderInputError(f"Placeholder </{name}> has no opening tag: {text!r}")
                parts.append(closing.pop(name))
            else:
                opening, closing[name] = self._open_tag(mark)
                parts.append(opening)
        parts.append(escape(text[position:]))
        return "".join(parts)

    def _table(self, table: TableContent, cells: list[list[str]] | None) -> str:
        """Return an HTML table.

        Args:
            table: Source table structure.
            cells: Cell texts replacing the source texts, or ``None`` for source texts.

        Returns:
            HTML table.
        """
        rows: list[str] = []
        for row_index, row in enumerate(table.rows):
            html_cells: list[str] = []
            for cell_index, cell in enumerate(row):
                tag = "th" if cell.header else "td"
                text = cells[row_index][cell_index] if cells is not None else cell.text
                spans = ""
                if cell.row_span > 1:
                    spans += f' rowspan="{cell.row_span}"'
                if cell.col_span > 1:
                    spans += f' colspan="{cell.col_span}"'
                html_cells.append(f"<{tag}{spans}>{text_html(text)}</{tag}>")
            rows.append("<tr>" + "".join(html_cells) + "</tr>")
        return "<table>" + "".join(rows) + "</table>"

    def _text_block(self, block: RenderBlock, body: str) -> str:
        """Wrap the inline HTML of a text block in its block element.

        Args:
            block: Block being rendered.
            body: Inline HTML of the block.

        Returns:
            Block HTML.
        """
        if block.type in _HEADING_TAGS:
            tag = _HEADING_TAGS[block.type]
            return f'<{tag} id="{heading_anchor(block.id)}">{body}</{tag}>'
        if block.type == BlockType.LIST_ITEM:
            if self._list_number.match(body):
                return f'<li class="numbered">{body}</li>'
            return f"<li>{self._list_bullet.sub('', body, count=1)}</li>"
        if block.type == BlockType.CAPTION:
            return f'<p class="caption">{body}</p>'
        if block.type == BlockType.FOOTNOTE:
            label = block.footnote_label
            prefix = f"<sup>{escape(label)}</sup> " if label else ""
            return f'<p class="footnote">{prefix}{body}</p>'
        if block.type == BlockType.CODE:
            return f"<pre>{body}</pre>"
        if self._attribution.match(body):
            return f'<p class="attribution">{body}</p>'
        return f"<p>{body}</p>"

    def _images(self, block: RenderBlock) -> tuple[str, float]:
        """Return the images of a block from the source PDF and their total width.

        Args:
            block: Figure or equation block.

        Returns:
            Image HTML and the summed crop width in points.
        """
        settings = self._settings
        crops = (
            self._cropper.figure(
                block.layout.boxes, settings.figure_padding_pt, settings.original_image_min_cover
            )
            if block.type == BlockType.FIGURE
            else self._cropper.crop(block.layout.boxes, settings.figure_padding_pt)
        )
        images = "".join(
            f'<img src="{crop.data_url}" alt="" style="width: {crop.width_pt:.1f}pt">'
            for crop in crops
        )
        return images, sum(crop.width_pt for crop in crops)

    def _image_block(self, block: RenderBlock) -> str:
        """Return a figure or equation cropped from the source PDF."""
        images, _width = self._images(block)
        if block.type == BlockType.EQUATION:
            return f'<div class="equation">{images}</div>'
        return f"<figure>{images}</figure>"

    def figure_row(self, blocks: list[RenderBlock]) -> str:
        """Return figures placed on one row, each preceded by its block marker.

        Figures keep their source width when the row fits and shrink in proportion
        otherwise.

        Args:
            blocks: Figure blocks of the row, in reading order.

        Returns:
            Row HTML.
        """
        contents = [self._images(block) for block in blocks]
        gap = self._settings.figure_row_gap_pt
        natural = sum(width for _, width in contents) + gap * (len(blocks) - 1)
        total = natural * _ROW_WIDTH_SLACK
        figures: list[str] = []
        for index, (block, (images, width)) in enumerate(zip(blocks, contents, strict=True)):
            margin = f" margin-left: {gap / total * 100:.2f}%;" if index else ""
            figures.append(
                f'{block_marker(block.id)}<figure style="width: {width:.1f}pt; '
                f'max-width: {width / total * 100:.2f}%;{margin}">{images}</figure>'
            )
        return f'<div class="figure-row">{"".join(figures)}</div>'

    def source_block(self, block: RenderBlock) -> str:
        """Render a block with its source text."""
        if block.type in _IMAGE_TYPES:
            return self._image_block(block)
        if block.type == BlockType.TABLE:
            return self._table(block.table, None) if block.table is not None else ""
        return self._text_block(block, self.inline(block.text, block.marks))

    def translated_block(self, block: RenderBlock) -> str:
        """Render a block with its translation.

        Blocks whose translation failed are rendered with their source content inside a
        container labelled as untranslated.

        Args:
            block: Block to render.

        Returns:
            Block HTML.

        Raises:
            RenderInputError: If a translated text block has no text.
        """
        translation = block.translation
        if translation.status == TranslationStatus.FAILED:
            label = escape(self._settings.labels.untranslated)
            return (
                f'<div class="untranslated"><span class="label">{label}</span>'
                f"{self.source_block(block)}</div>"
            )
        if translation.status == TranslationStatus.SKIPPED:
            return self.source_block(block)
        if block.type == BlockType.TABLE and block.table is not None:
            return self._table(block.table, translation.cells)
        if translation.text is None:
            raise RenderInputError(f"Translated block {block.id} has no text")
        return self._text_block(block, self.inline(translation.text, block.marks))

    def _running_css(self, body: str) -> str:
        """Return the page header and footer rules of a book body.

        Args:
            body: Book body HTML.

        Returns:
            Stylesheet rules for ``running_style``; with the ``book`` style the left
            footer shows the chapter title when the body has ``h1`` chapters, the right
            footer shows the title of the last chapter or ``h2`` heading (``h3`` when
            there is no ``h2``), and either title is left out when unset.
        """
        s = self._settings
        family = _font_stack(s.fonts.heading, "sans-serif")
        font = f"font-size: 8.5pt; color: #666; font-family: {family};"
        if s.running_style == "centered":
            return (
                f"@page {{ @top-center {{ content: string(running); {font} }}\n"
                f"  @bottom-center {{ content: counter(page); {font} }} }}\n"
                "@page :first { @top-center { content: none; } }\n"
                "h1, h2, h3 { string-set: running content(text); }\n"
                ".toc h1 { string-set: none; }\n"
            )
        tags = {tag for tag, _anchor, _inner in _HEADING_HTML.findall(body)}
        section_tag = "h2" if "h2" in tags else "h3"
        separator = f'"{_RUNNING_SEPARATOR}"'
        chapter_rule = (
            f"h1 {{ string-set: chapter {separator} content(text),"
            f" section content(text) {separator}; }}\n"
            if "h1" in tags
            else ""
        )
        return (
            "@page :left { @bottom-left {"
            f" content: counter(page) string(chapter); {font} }} }}\n"
            "@page :right { @bottom-right {"
            f" content: string(section) counter(page); {font} }} }}\n"
            "@page :nth(1 of chapter):left { @bottom-left { content: counter(page); } }\n"
            "@page :nth(1 of chapter):right { @bottom-right { content: counter(page); } }\n"
            f"{chapter_rule}"
            f"{section_tag} {{ string-set: section content(text) {separator}; }}\n"
            ".toc h1 { string-set: none; }\n"
        )

    def _document(self, title: str, lang: str, body: str, extra_css: str = "") -> str:
        """Wrap body HTML in a complete document.

        Args:
            title: Document title.
            lang: Language code of the document.
            body: Body HTML.
            extra_css: Rules appended to the stylesheet.

        Returns:
            HTML document.
        """
        return (
            f'<!doctype html><html lang="{escape(lang)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{escape(title)}</title><style>{self._css()}{extra_css}</style></head>"
            f"<body>{body}</body></html>"
        )

    def book(self, document: RenderDocument) -> str:
        """Return the translated book as an HTML document.

        Page headers, page footers and list containers are omitted; consecutive list
        items are grouped into one list, and figures that sit side by side on a source
        page are placed on one row. Each rendered block is preceded by the HTML comment
        returned by ``block_marker``. When chapters start on a new page, each chapter is
        wrapped in a ``section`` of the ``chapter`` page group.

        Args:
            document: Render document.

        Returns:
            HTML document.
        """
        parts: list[str] = []
        in_list = False
        in_chapter = False
        blocks = [block for block in document.blocks if block.type not in _SKIPPED_TYPES]
        breaks = self._breaks_chapters(blocks)
        rows = figure_rows(blocks, self._settings.figure_row_min_overlap)
        openers = _chapter_openers(rows) if breaks else set()
        for index, row in enumerate(rows):
            block = row[0]
            is_item = block.type == BlockType.LIST_ITEM
            if is_item and not in_list:
                parts.append("<ul>")
            elif not is_item and in_list:
                parts.append("</ul>")
            in_list = is_item
            if index in openers:
                if in_chapter:
                    parts.append(_CHAPTER_SECTION_CLOSE)
                parts.append(_CHAPTER_SECTION_OPEN)
                in_chapter = True
            if len(row) > 1:
                parts.append(self.figure_row(row))
                continue
            parts.append(block_marker(block.id))
            parts.append(self.translated_block(block))
        if in_list:
            parts.append("</ul>")
        if in_chapter:
            parts.append(_CHAPTER_SECTION_CLOSE)
        body = "".join(parts)
        title = document.source.file_name
        return self._document(
            title,
            document.translation.target_lang_code,
            self._toc(body) + body,
            self._running_css(body),
        )

    def _breaks_chapters(self, blocks: list[RenderBlock]) -> bool:
        """Return whether chapters start on a new page.

        Args:
            blocks: Rendered blocks.

        Returns:
            True when the source pages per chapter average at least
            ``chapter_break_min_pages``.
        """
        chapters = sum(block.type == BlockType.CHAPTER for block in blocks)
        if not chapters:
            return False
        pages = {box.page for block in blocks for box in block.layout.boxes}
        return len(pages) / chapters >= self._settings.chapter_break_min_pages

    def _toc(self, body: str) -> str:
        """Return the table of contents of a book body, or nothing for few headings.

        Chapters and sections are listed when the body has any; otherwise the other
        headings are.

        Args:
            body: Book body HTML whose ``h1``, ``h2`` and ``h3`` headings carry an id.

        Returns:
            HTML of the table of contents page, or an empty string when fewer headings
            than ``toc_min_headings`` would be listed.
        """
        headings = _HEADING_HTML.findall(body)
        structured = [heading for heading in headings if heading[0] != "h3"]
        headings = structured or headings
        if len(headings) < self._settings.toc_min_headings:
            return ""
        items = "".join(
            f'<li class="level-{tag[1]}">'
            f'<a href="#{anchor}">{_TAG_HTML.sub("", inner).strip()}</a></li>'
            for tag, anchor, inner in headings
        )
        title = escape(self._settings.labels.contents)
        return f'<nav class="toc"><h1>{title}</h1><ol>{items}</ol></nav>'

    def review(self, document: RenderDocument) -> str:
        """Return a side-by-side page of source and translated blocks.

        Args:
            document: Render document.

        Returns:
            HTML document.
        """
        labels = self._settings.labels
        rows = [
            f"<tr><th>{escape(labels.status_column)}</th>"
            f"<th>{escape(labels.source_column)}</th>"
            f"<th>{escape(labels.translation_column)}</th></tr>"
        ]
        for block in document.blocks:
            translation = block.translation
            if translation.status == TranslationStatus.SKIPPED:
                continue
            notes = [translation.status.value, *translation.review]
            if translation.error:
                notes.append(translation.error)
            css = ""
            if translation.status == TranslationStatus.FAILED:
                css = ' class="failed"'
            elif translation.review:
                css = ' class="flagged"'
            meta = (
                f"{escape(block.id)}<br>{escape(block.type.value)}, "
                f"p.{block.layout.boxes[0].page}<br>{escape('; '.join(notes))}"
            )
            rows.append(
                f'<tr{css}><td class="meta">{meta}</td>'
                f"<td>{self.source_block(block)}</td>"
                f"<td>{self.translated_block(block)}</td></tr>"
            )
        body = (
            f"<h1>{escape(labels.review_title)}: {escape(document.source.file_name)}</h1>"
            f'<table class="review">{"".join(rows)}</table>'
        )
        return self._document(labels.review_title, document.translation.target_lang_code, body)
