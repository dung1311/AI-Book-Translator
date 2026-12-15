"""Schemas for the PDF inspection report and its threshold settings."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, PositiveFloat, PositiveInt

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.common import NonNegativeInt, PageNumber, Ratio, SourceInfo, StrictModel

INSPECTION_SCHEMA_VERSION = "1.0"


class LayoutSettings(StrictModel):
    """Docling layout model settings.

    Attributes:
        preset: Docling ``LayoutObjectDetectionOptions`` preset identifier.
        device: Inference device.
        artifacts_path: Directory containing pre-downloaded Docling models,
            relative paths resolve against the current working directory.
        score_threshold: Minimum confidence score of a layout prediction.
    """

    preset: str
    device: Literal["cpu", "cuda"]
    artifacts_path: str
    score_threshold: Ratio


class OcrSettings(StrictModel):
    """RapidOCR settings for pages without a text layer.

    Attributes:
        model_dir: Directory containing the model files, relative paths resolve against
            the current working directory.
        ocr_version: RapidOCR ``OCRVersion`` value of the detection and recognition models.
        model_type: RapidOCR ``ModelType`` value of the detection and recognition models.
        det_model: Text detection model file name.
        rec_model: Text recognition model file name.
        rec_keys: Recognition character dictionary file name.
        cls_model: Text direction classification model file name.
        device: Inference device.
        dpi: Resolution of the page images read by OCR.
        min_text_score: Minimum recognition confidence of a kept text line.
        font_file: TrueType font of the invisible text layer written for OCR lines.
    """

    model_dir: str
    ocr_version: str
    model_type: str
    det_model: str
    rec_model: str
    rec_keys: str
    cls_model: str
    device: Literal["cpu", "cuda"]
    dpi: PositiveInt
    min_text_score: Ratio
    font_file: str


class ScanThresholds(StrictModel):
    """Thresholds for flagging scanned pages.

    Attributes:
        min_image_coverage: Minimum fraction of the page area covered by images.
        max_visible_chars: Visible character count below which a page has no text layer.
        min_invisible_char_ratio: Minimum invisible / total character ratio for an OCR layer.
        min_broken_chars: Fewest text layer characters for a page to be checked for a
            broken text layer.
        min_broken_ratio: Minimum fraction of undecodable characters that makes a text
            layer broken.
        min_broken_block_chars: Fewest undecodable characters that make the text of a
            single block broken.
    """

    min_image_coverage: Ratio
    max_visible_chars: NonNegativeInt
    min_invisible_char_ratio: Ratio
    min_broken_chars: NonNegativeInt
    min_broken_ratio: Ratio
    min_broken_block_chars: NonNegativeInt


class ColumnThresholds(StrictModel):
    """Settings for multi-column detection from layout regions.

    Attributes:
        body_labels: Docling layout labels counted as body regions.
        min_shared_height_pt: Minimum height in points of a horizontal band
            in which regions count as side by side.
    """

    body_labels: Annotated[list[str], Field(min_length=1)]
    min_shared_height_pt: Annotated[float, Field(gt=0.0)]


class VerticalTextThresholds(StrictModel):
    """Thresholds for vertical text detection.

    Attributes:
        direction_tolerance_deg: Maximum angular deviation in degrees from vertical
            for a span direction to count as vertical.
        min_vertical_char_ratio: Minimum vertical / visible character ratio to flag a page.
    """

    direction_tolerance_deg: Annotated[float, Field(ge=0.0, le=45.0)]
    min_vertical_char_ratio: Ratio


class PreviewSettings(StrictModel):
    """Drawing settings for layout preview images.

    Attributes:
        image_scale: Page render scale, 1.0 corresponds to 72 DPI.
        box_line_width_px: Region outline width in pixels.
        label_font_size_px: Region label font size in pixels.
        fill_alpha: Opacity (0-255) of the region fill colour.
    """

    image_scale: Annotated[float, Field(gt=0.0)]
    box_line_width_px: Annotated[int, Field(ge=1)]
    label_font_size_px: Annotated[int, Field(ge=1)]
    fill_alpha: Annotated[int, Field(ge=0, le=255)]


class ExtractSettings(StrictModel):
    """Settings for the ``extract`` command.

    Attributes:
        backend: Extractor backend name.
        batch_pages: Pages read by the backend per batch.
        label_map: Block type for every Docling layout label.
    """

    backend: str
    batch_pages: PositiveInt
    label_map: dict[str, Annotated[BlockType, Field(strict=False)]]


class VlmSettings(StrictModel):
    """Vision-language model endpoint used for table recognition.

    Attributes:
        base_url: Base URL of an OpenAI-compatible API, e.g. ``http://localhost:11434/v1``.
        model: Model name served by the endpoint.
        temperature: Sampling temperature.
        reasoning_effort: Reasoning effort passed to the endpoint; ``none`` disables thinking.
        timeout_s: Request timeout in seconds.
        system_prompt: System message.
        user_prompt: User message sent together with the table image.
    """

    base_url: str
    model: str
    temperature: Annotated[float, Field(ge=0.0)]
    reasoning_effort: Literal["none", "low", "medium", "high"]
    timeout_s: Annotated[float, Field(gt=0.0)]
    system_prompt: Annotated[str, Field(min_length=1)]
    user_prompt: Annotated[str, Field(min_length=1)]


class TableSettings(StrictModel):
    """Settings for table structure recognition.

    Attributes:
        image_dpi: Resolution of the cropped table image.
        crop_padding_pt: Margin in points added around the table box before cropping.
        word_overlap_ratio: Minimum share of a PDF word's area inside the table box
            for the word to belong to the table.
        min_precision: Minimum share of recognised words found in the PDF text layer.
        min_recall: Minimum share of PDF words found in the recognised text.
        vlm: Vision-language model endpoint.
    """

    image_dpi: Annotated[int, Field(ge=1)]
    crop_padding_pt: Annotated[float, Field(ge=0.0)]
    word_overlap_ratio: Ratio
    min_precision: Ratio
    min_recall: Ratio
    vlm: VlmSettings


class TextSettings(StrictModel):
    """Settings for extracting styled text from the PDF text layer.

    Attributes:
        math_fonts: Regular expressions matching fonts used only for mathematics.
        ambiguous_fonts: Regular expressions matching fonts used for both text and
            mathematics; spans in these fonts are mathematics only next to a math span.
        code_fonts: Regular expressions matching monospace fonts; text spans in these
            fonts, or flagged monospace by the PDF, are code.
        math_join_gap_pt: Maximum horizontal gap in points between spans on one line
            for them to count as adjacent.
        footnote_marker_pattern: Regular expression a superscript span must match to be
            a footnote marker.
        min_vertical_overlap: Minimum vertical overlap between a span and a block box,
            relative to the shorter height, for the span to belong to the box.
        min_paragraph_indent_pt: Minimum indent of a line from the left edge of the
            other lines of its paragraph box for the line to start a new paragraph.
        max_paragraph_indent_pt: Maximum such indent.
        min_short_line_gap_pt: Minimum gap between a line's end and the right edge of
            its box for the line to end a paragraph.
        paragraph_end_pattern: Regular expression matching the end of a line that ends
            a paragraph regardless of its length.
    """

    math_fonts: list[str]
    ambiguous_fonts: list[str]
    code_fonts: list[str]
    math_join_gap_pt: Annotated[float, Field(ge=0.0)]
    footnote_marker_pattern: Annotated[str, Field(min_length=1)]
    min_vertical_overlap: Annotated[float, Field(gt=0.0, le=1.0)]
    min_paragraph_indent_pt: Annotated[float, Field(gt=0.0)]
    max_paragraph_indent_pt: Annotated[float, Field(gt=0.0)]
    min_short_line_gap_pt: Annotated[float, Field(gt=0.0)]
    paragraph_end_pattern: Annotated[str, Field(min_length=1)]


class MergeSettings(StrictModel):
    """Settings for joining paragraphs split by page or region breaks.

    Attributes:
        continuations: Block types that can be joined with a following block, mapped to
            the types the following block may have; the joined block keeps the first
            block's type.
        skip_types: Block types that may lie between the two parts; they are moved
            after the joined block.
        ignorable_pattern: Regular expression matching the whole text of a paragraph
            that may lie between the two parts, such as a stray page number.
        continue_end_pattern: Regular expression the end of a paragraph's text must
            match for the paragraph to continue in the next one.
        continue_start_pattern: Regular expression the start of the next paragraph's
            text must match for it to be a continuation.
    """

    continuations: Annotated[
        dict[
            Annotated[BlockType, Field(strict=False)],
            list[Annotated[BlockType, Field(strict=False)]],
        ],
        Field(min_length=1),
    ]
    skip_types: list[Annotated[BlockType, Field(strict=False)]]
    ignorable_pattern: Annotated[str, Field(min_length=1)]
    continue_end_pattern: Annotated[str, Field(min_length=1)]
    continue_start_pattern: Annotated[str, Field(min_length=1)]


class StructureSettings(StrictModel):
    """Settings for marking headings as chapters or sections.

    Attributes:
        min_title_similarity: Minimum similarity ratio between an outline title and a
            heading text, both without numbering, case and punctuation.
        min_word_coverage: Minimum share of outline title words found in a heading that
            does not reach ``min_title_similarity``.
        max_heading_words_ratio: Maximum heading word count, relative to the outline
            title's, for a match by word coverage.
        page_tolerance: Pages an outline target may differ from the heading's page.
        min_outline_match: Fraction of outline entries that must match a heading for
            the outline to be used.
        numbering_pattern: Regular expression matching the leading section number of a
            heading, with the dotted number in group ``number``.
        chapter_pattern: Regular expression matching a heading that names a chapter,
            matched case-insensitively at the start; the match is ignored when an
            outline title is compared with a heading, and a heading holding only the
            match is joined to the chapter heading after it on the same page.
        part_pattern: Regular expression matching an outline title that names a part
            of the book, matched case-insensitively at the start; entries nested in a
            part are one level shallower, so the part's chapters are chapters.
        min_chapters: Chapter-level headings required to use numbering when there is no
            usable outline.
    """

    min_title_similarity: Ratio
    min_word_coverage: Ratio
    max_heading_words_ratio: PositiveFloat
    page_tolerance: NonNegativeInt
    min_outline_match: Ratio
    numbering_pattern: Annotated[str, Field(min_length=1)]
    chapter_pattern: Annotated[str, Field(min_length=1)]
    part_pattern: Annotated[str, Field(min_length=1)]
    min_chapters: PositiveInt


class ReadingOrderSettings(StrictModel):
    """Settings for ordering the blocks of a page by recursive XY-cut.

    Attributes:
        top_types: Block types placed before the other blocks of their page.
        bottom_types: Block types placed after the other blocks of their page.
        min_column_gap_pt: Minimum width of an empty vertical strip that separates
            columns.
        min_row_gap_pt: Minimum height of an empty horizontal strip that separates
            rows of blocks.
    """

    top_types: list[Annotated[BlockType, Field(strict=False)]]
    bottom_types: list[Annotated[BlockType, Field(strict=False)]]
    min_column_gap_pt: Annotated[float, Field(gt=0.0)]
    min_row_gap_pt: Annotated[float, Field(ge=0.0)]


class PageNumberSettings(StrictModel):
    """Settings for recognising page numbers that the layout model labels as text.

    Attributes:
        pattern: Regular expression a block's whole text must match.
        max_margin_ratio: Largest distance from the top or bottom page edge to the
            block, relative to the page height.
    """

    pattern: Annotated[str, Field(min_length=1)]
    max_margin_ratio: Annotated[float, Field(gt=0.0, lt=0.5)]


class InspectionSettings(StrictModel):
    """Complete threshold set used by the PDF inspector. Every field is required.

    Attributes:
        layout: Docling layout model settings.
        scan: Scanned page thresholds.
        columns: Multi-column thresholds.
        vertical_text: Vertical text thresholds.
        scripts: Unicode script names counted per page, e.g. ``Latin`` or ``Han``.
        preview: Layout preview drawing settings.
        extract: Extraction settings.
        table: Table recognition settings.
        text: Styled text extraction settings.
        merge: Paragraph joining settings.
        reading_order: Page reading order settings.
        ocr: OCR settings for pages without a text layer.
        structure: Chapter and section detection settings.
        page_numbers: Page number recognition settings.
    """

    layout: LayoutSettings
    scan: ScanThresholds
    columns: ColumnThresholds
    vertical_text: VerticalTextThresholds
    scripts: Annotated[list[str], Field(min_length=1)]
    preview: PreviewSettings
    extract: ExtractSettings
    table: TableSettings
    text: TextSettings
    merge: MergeSettings
    reading_order: ReadingOrderSettings
    ocr: OcrSettings
    structure: StructureSettings
    page_numbers: PageNumberSettings


class ScanKind(StrEnum):
    """Kind of scanned page."""

    NO_TEXT_LAYER = "no_text_layer"
    INVISIBLE_OCR_LAYER = "invisible_ocr_layer"


class DocumentInfo(StrictModel):
    """Document-level properties.

    Attributes:
        page_count: Number of pages.
        metadata: PDF metadata dictionary as reported by PyMuPDF.
        has_outline: Whether the document has a non-empty outline.
        outline_entry_count: Number of outline entries.
        repaired: Whether PyMuPDF repaired the file while opening it.
    """

    page_count: PageNumber
    metadata: dict[str, str | None]
    has_outline: bool
    outline_entry_count: NonNegativeInt
    repaired: bool


class FontInfo(StrictModel):
    """Font referenced by one or more pages.

    Attributes:
        xref: PDF cross-reference number of the font object.
        base_font: Base font name.
        font_type: PDF font subtype, e.g. ``Type1`` or ``TrueType``.
        encoding: Font encoding name.
        ext: Embedded font file extension, ``n/a`` when not embedded.
        embedded: Whether the font program is embedded.
        pages: 1-based page numbers using this font.
    """

    xref: Annotated[int, Field(ge=0)]
    base_font: str
    font_type: str
    encoding: str
    ext: str
    embedded: bool
    pages: list[PageNumber]


class ScriptStats(StrictModel):
    """Character counts per Unicode script for the whole document.

    Attributes:
        char_counts: Character count per configured script.
        dominant: Script with the highest count, ``None`` when no configured script occurs.
    """

    char_counts: dict[str, NonNegativeInt]
    dominant: str | None


class ColumnEstimate(StrictModel):
    """Column layout estimate for one page.

    Attributes:
        estimated_columns: Maximum number of side-by-side body regions in a horizontal band,
            or 0 when the page has no body region.
        gutters: Gutter intervals ``[x0, x1]`` in displayed page coordinates (points).
    """

    estimated_columns: NonNegativeInt
    gutters: list[tuple[float, float]]


class PageFlags(StrictModel):
    """Classification flags for one page."""

    scan: ScanKind | None
    multi_column: bool
    vertical_text: bool


class PageInfo(StrictModel):
    """Inspection metrics for one page.

    Attributes:
        number: 1-based page number.
        width: Displayed page width in points (after rotation).
        height: Displayed page height in points (after rotation).
        rotation: Page rotation in degrees.
        visible_char_count: Non-whitespace characters rendered visibly.
        invisible_char_count: Non-whitespace characters with an invisible or clip-only
            rendering mode.
        char_density: Visible characters per square inch.
        image_count: Number of bitmap resources on the page.
        image_coverage: Fraction of the page area covered by the union of image boxes.
        script_counts: Character count per configured script.
        columns: Column layout estimate.
        vertical_char_ratio: Vertical / visible character ratio.
        flags: Classification flags.
    """

    number: PageNumber
    width: float
    height: float
    rotation: int
    visible_char_count: NonNegativeInt
    invisible_char_count: NonNegativeInt
    char_density: Annotated[float, Field(ge=0.0)]
    image_count: NonNegativeInt
    image_coverage: Ratio
    script_counts: dict[str, NonNegativeInt]
    columns: ColumnEstimate
    vertical_char_ratio: Ratio
    flags: PageFlags


class InspectionSummary(StrictModel):
    """1-based page numbers grouped by flag."""

    scan_pages: list[PageNumber]
    multi_column_pages: list[PageNumber]
    vertical_text_pages: list[PageNumber]


class InspectionReport(StrictModel):
    """Full PDF inspection report serialized to ``inspection.json``."""

    schema_version: str
    inspector_version: str
    inspected_at: datetime
    source: SourceInfo
    document: DocumentInfo
    fonts: list[FontInfo]
    scripts: ScriptStats
    pages: list[PageInfo]
    summary: InspectionSummary
    settings: InspectionSettings
