"""Per-page inspection metrics from Docling parsed pages and layout predictions."""

import math
from dataclasses import dataclass

import regex
from docling.datamodel.base_models import Page
from docling_core.types.doc.page import PdfCellRenderingMode, PdfTextCell, SegmentedPdfPage

from abt_contracts.ir.inspection import (
    ColumnEstimate,
    InspectionSettings,
    PageFlags,
    PageInfo,
    ScanKind,
)
from abt_extraction.errors import InvalidPdfError, LayoutAnalysisError
from abt_extraction.inspect.geometry import Box, clip_box, count_columns, union_area

_POINTS_PER_INCH = 72.0
_INVISIBLE_MODES = frozenset({PdfCellRenderingMode.INVISIBLE, PdfCellRenderingMode.ONLY_CLIPPING})


@dataclass
class _TextStats:
    """Character statistics collected from the text line cells of a page."""

    visible_chars: int
    invisible_chars: int
    vertical_chars: int
    text: str


def _is_vertical(cell: PdfTextCell, tolerance_deg: float) -> bool:
    """Return whether a text cell's baseline runs vertically.

    Args:
        cell: Text line cell from ``docling-parse``.
        tolerance_deg: Maximum deviation in degrees from a vertical direction.

    Returns:
        True when the angle of the cell's bottom edge is within ``tolerance_deg`` of ±90°.
    """
    rect = cell.rect
    angle = abs(math.degrees(math.atan2(rect.r_y1 - rect.r_y0, rect.r_x1 - rect.r_x0)))
    return abs(angle - 90.0) <= tolerance_deg


def _collect_text(parsed: SegmentedPdfPage, page_number: int, tolerance_deg: float) -> _TextStats:
    """Count visible, invisible and vertical non-whitespace characters on a page.

    Args:
        parsed: Parsed page from ``docling-parse``.
        page_number: 1-based page number.
        tolerance_deg: Vertical direction tolerance in degrees.

    Returns:
        Collected character statistics and the concatenated non-whitespace text.

    Raises:
        LayoutAnalysisError: If a text cell carries no PDF rendering information.
    """
    visible = invisible = vertical = 0
    parts: list[str] = []
    for cell in parsed.textline_cells:
        if not isinstance(cell, PdfTextCell):
            raise LayoutAnalysisError(f"Page {page_number} has a text cell without PDF metadata")
        glyphs = "".join(char for char in cell.text if not char.isspace())
        if not glyphs:
            continue
        parts.append(glyphs)
        if cell.rendering_mode in _INVISIBLE_MODES:
            invisible += len(glyphs)
            continue
        visible += len(glyphs)
        if _is_vertical(cell, tolerance_deg):
            vertical += len(glyphs)
    return _TextStats(visible, invisible, vertical, "".join(parts))


def _body_boxes(page: Page, page_number: int, body_labels: list[str]) -> list[Box]:
    """Return the boxes of layout regions whose label is a body label.

    Args:
        page: Docling page with layout predictions.
        page_number: 1-based page number.
        body_labels: Layout labels counted as body regions.

    Returns:
        Region boxes in top-left page coordinates.

    Raises:
        LayoutAnalysisError: If the page has no layout predictions.
    """
    if page.predictions.layout is None:
        raise LayoutAnalysisError(f"Page {page_number} has no layout predictions")
    return [
        cluster.bbox.as_tuple()
        for cluster in page.predictions.layout.clusters
        if cluster.label.value in body_labels
    ]


def _classify_scan(
    image_coverage: float, visible: int, invisible: int, settings: InspectionSettings
) -> ScanKind | None:
    """Classify a page as scanned or not.

    Args:
        image_coverage: Fraction of the page covered by images.
        visible: Visible character count.
        invisible: Invisible character count.
        settings: Inspection thresholds.

    Returns:
        The scan kind, or ``None`` when the page is not considered scanned.
    """
    thresholds = settings.scan
    if image_coverage < thresholds.min_image_coverage:
        return None
    total = visible + invisible
    if total and invisible / total >= thresholds.min_invisible_char_ratio:
        return ScanKind.INVISIBLE_OCR_LAYER
    if visible < thresholds.max_visible_chars:
        return ScanKind.NO_TEXT_LAYER
    return None


def inspect_page(
    page: Page,
    page_number: int,
    rotation: int,
    settings: InspectionSettings,
    script_patterns: dict[str, regex.Pattern[str]],
) -> PageInfo:
    """Compute inspection metrics and flags for a single page.

    Geometry and text direction are evaluated in displayed (rotated) page coordinates.

    Args:
        page: Docling page with parsed data and layout predictions.
        page_number: 1-based page number.
        rotation: Page rotation in degrees.
        settings: Inspection thresholds.
        script_patterns: Compiled character pattern per configured script.

    Returns:
        Metrics and flags for the page.

    Raises:
        InvalidPdfError: If the page has zero area.
        LayoutAnalysisError: If parsed data or layout predictions are incomplete.
    """
    parsed = page.parsed_page
    if parsed is None or page.size is None:
        raise LayoutAnalysisError(f"Page {page_number} has no parsed data")
    width, height = page.size.width, page.size.height
    frame_area = width * height
    if frame_area <= 0:
        raise InvalidPdfError(f"Page {page_number} has zero area")
    frame: Box = (0.0, 0.0, width, height)

    stats = _collect_text(parsed, page_number, settings.vertical_text.direction_tolerance_deg)
    script_counts = {
        name: len(pattern.findall(stats.text)) for name, pattern in script_patterns.items()
    }

    bitmaps = parsed.bitmap_resources
    image_boxes = [
        clipped
        for bitmap in bitmaps
        if (
            clipped := clip_box(
                bitmap.rect.to_bounding_box().to_top_left_origin(height).as_tuple(), frame
            )
        )
        is not None
    ]
    image_coverage = min(1.0, union_area(image_boxes) / frame_area)

    estimated_columns, gutters = count_columns(
        _body_boxes(page, page_number, settings.columns.body_labels),
        settings.columns.min_shared_height_pt,
    )

    vertical_ratio = stats.vertical_chars / stats.visible_chars if stats.visible_chars else 0.0
    area_sq_inch = frame_area / (_POINTS_PER_INCH * _POINTS_PER_INCH)

    return PageInfo(
        number=page_number,
        width=width,
        height=height,
        rotation=rotation,
        visible_char_count=stats.visible_chars,
        invisible_char_count=stats.invisible_chars,
        char_density=stats.visible_chars / area_sq_inch,
        image_count=len(bitmaps),
        image_coverage=image_coverage,
        script_counts=script_counts,
        columns=ColumnEstimate(estimated_columns=estimated_columns, gutters=gutters),
        vertical_char_ratio=vertical_ratio,
        flags=PageFlags(
            scan=_classify_scan(
                image_coverage, stats.visible_chars, stats.invisible_chars, settings
            ),
            multi_column=estimated_columns > 1,
            vertical_text=vertical_ratio >= settings.vertical_text.min_vertical_char_ratio,
        ),
    )
