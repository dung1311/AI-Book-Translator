"""Docling layout analysis for page inspection."""

import os
from pathlib import Path

from docling.datamodel.accelerator_options import AcceleratorOptions
from docling.datamodel.base_models import ConversionStatus, InputFormat, Page
from docling.datamodel.document import ConversionResult
from docling.datamodel.object_detection_engine_options import (
    TransformersObjectDetectionEngineOptions,
)
from docling.datamodel.pipeline_options import LayoutObjectDetectionOptions, PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.exceptions import AcceleratorDeviceNotAvailableError, ConversionError

from abt_contracts.ir.inspection import LayoutSettings
from abt_extraction.errors import LayoutAnalysisError, LayoutModelError

_HF_OFFLINE_ENV = "HF_HUB_OFFLINE"


_CONVERTERS: dict[tuple[str, Path, float | None], DocumentConverter] = {}


def _converter(
    layout: LayoutSettings, artifacts_path: Path, page_image_scale: float | None
) -> DocumentConverter:
    """Return a converter for the settings, built once per process.

    Args:
        layout: Layout model settings.
        artifacts_path: Existing directory with pre-downloaded models.
        page_image_scale: Scale of rendered page images, or ``None`` to skip rendering.

    Returns:
        The cached or newly built converter.
    """
    key = (layout.model_dump_json(), artifacts_path, page_image_scale)
    if key not in _CONVERTERS:
        _CONVERTERS[key] = _build_converter(layout, artifacts_path, page_image_scale)
    return _CONVERTERS[key]


def _build_converter(
    layout: LayoutSettings, artifacts_path: Path, page_image_scale: float | None
) -> DocumentConverter:
    """Create a Docling converter that runs only parsing and layout analysis.

    Args:
        layout: Layout model settings.
        artifacts_path: Existing directory with pre-downloaded models.
        page_image_scale: Scale of rendered page images, or ``None`` to skip rendering.

    Returns:
        The configured converter.
    """
    layout_options = LayoutObjectDetectionOptions.from_preset(
        layout.preset,
        engine_options=TransformersObjectDetectionEngineOptions(
            score_threshold=layout.score_threshold
        ),
    )
    pipeline_options = PdfPipelineOptions(
        do_ocr=False,
        do_table_structure=False,
        generate_parsed_pages=True,
        artifacts_path=artifacts_path,
        accelerator_options=AcceleratorOptions(device=layout.device),
        layout_options=layout_options,
    )
    if page_image_scale is not None:
        pipeline_options.generate_page_images = True
        pipeline_options.images_scale = page_image_scale
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
    )


def run_docling(
    pdf_path: Path,
    layout: LayoutSettings,
    first_page: int,
    last_page: int,
    page_image_scale: float | None,
) -> ConversionResult:
    """Parse a page range of a PDF with Docling and run the layout model on it, offline.

    Args:
        pdf_path: Path to the PDF file.
        layout: Layout model settings.
        first_page: First 1-based page to process.
        last_page: Last 1-based page to process, inclusive.
        page_image_scale: Scale of rendered page images kept on each page,
            or ``None`` to skip rendering.

    Returns:
        The successful conversion result covering exactly the requested pages.

    Raises:
        LayoutModelError: If the model directory or files are missing, or the device is
            unavailable.
        LayoutAnalysisError: If conversion fails or the returned pages differ from the
            requested range.
    """
    artifacts_path = Path(layout.artifacts_path).resolve()
    if not artifacts_path.is_dir():
        raise LayoutModelError(
            f"Layout model directory not found: {artifacts_path}. Download it with: "
            f"uv run docling-tools models download layout -o {layout.artifacts_path}"
        )
    os.environ[_HF_OFFLINE_ENV] = "1"

    converter = _converter(layout, artifacts_path, page_image_scale)
    try:
        result = converter.convert(
            pdf_path, raises_on_error=True, page_range=(first_page, last_page)
        )
    except FileNotFoundError as exc:
        raise LayoutModelError(
            f"Layout model files missing in {artifacts_path}: {exc}. Download them with: "
            f"uv run docling-tools models download layout -o {layout.artifacts_path}"
        ) from exc
    except AcceleratorDeviceNotAvailableError as exc:
        raise LayoutModelError(f"Layout device {layout.device!r} is unavailable: {exc}") from exc
    except ConversionError as exc:
        raise LayoutAnalysisError(f"Docling failed to analyse {pdf_path}: {exc}") from exc

    if result.status != ConversionStatus.SUCCESS:
        raise LayoutAnalysisError(f"Docling conversion status {result.status.value} for {pdf_path}")
    returned = sorted(page.page_no for page in result.pages)
    if returned != list(range(first_page, last_page + 1)):
        raise LayoutAnalysisError(
            f"Docling returned pages {returned}, expected {first_page}-{last_page}"
        )
    return result


def ordered_pages(result: ConversionResult) -> list[Page]:
    """Return the pages of a conversion result sorted by page number.

    Args:
        result: Docling conversion result.

    Returns:
        Pages in ascending page number order.
    """
    return sorted(result.pages, key=lambda page: page.page_no)
