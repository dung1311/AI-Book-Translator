"""Schemas for the PDF inspection report and its threshold settings."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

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


class ScanThresholds(StrictModel):
    """Thresholds for flagging scanned pages.

    Attributes:
        min_image_coverage: Minimum fraction of the page area covered by images.
        max_visible_chars: Visible character count below which a page has no text layer.
        min_invisible_char_ratio: Minimum invisible / total character ratio for an OCR layer.
    """

    min_image_coverage: Ratio
    max_visible_chars: NonNegativeInt
    min_invisible_char_ratio: Ratio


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
        label_map: Block type for every Docling layout label.
    """

    backend: str
    label_map: dict[str, Annotated[BlockType, Field(strict=False)]]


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
    """

    layout: LayoutSettings
    scan: ScanThresholds
    columns: ColumnThresholds
    vertical_text: VerticalTextThresholds
    scripts: Annotated[list[str], Field(min_length=1)]
    preview: PreviewSettings
    extract: ExtractSettings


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
