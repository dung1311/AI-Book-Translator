"""Docling layout analysis for page inspection."""

import os
from pathlib import Path

from docling.datamodel.accelerator_options import AcceleratorOptions
from docling.datamodel.base_models import ConversionStatus, InputFormat, Page
from docling.datamodel.object_detection_engine_options import (
    TransformersObjectDetectionEngineOptions,
)
from docling.datamodel.pipeline_options import LayoutObjectDetectionOptions, PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.exceptions import AcceleratorDeviceNotAvailableError, ConversionError

from abt_contracts.ir.inspection import LayoutSettings
from abt_extraction.errors import LayoutAnalysisError, LayoutModelError

_HF_OFFLINE_ENV = "HF_HUB_OFFLINE"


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


def analyse_layout(
    pdf_path: Path,
    layout: LayoutSettings,
    expected_pages: int,
    page_image_scale: float | None,
) -> list[Page]:
    """Parse a PDF with Docling and run the layout model on every page, offline.

    Args:
        pdf_path: Path to the PDF file.
        layout: Layout model settings.
        expected_pages: Page count reported by PyMuPDF.
        page_image_scale: Scale of rendered page images kept on each page,
            or ``None`` to skip rendering.

    Returns:
        Docling pages sorted by page number, each with ``parsed_page`` and layout predictions.

    Raises:
        LayoutModelError: If the model directory or files are missing, or the device is
            unavailable.
        LayoutAnalysisError: If conversion fails or the page count differs from
            ``expected_pages``.
    """
    artifacts_path = Path(layout.artifacts_path).resolve()
    if not artifacts_path.is_dir():
        raise LayoutModelError(
            f"Layout model directory not found: {artifacts_path}. Download it with: "
            f"uv run docling-tools models download layout -o {layout.artifacts_path}"
        )
    os.environ[_HF_OFFLINE_ENV] = "1"

    converter = _build_converter(layout, artifacts_path, page_image_scale)
    try:
        result = converter.convert(pdf_path, raises_on_error=True)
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
    if len(result.pages) != expected_pages:
        raise LayoutAnalysisError(
            f"Docling returned {len(result.pages)} pages, PyMuPDF reported {expected_pages}"
        )
    return sorted(result.pages, key=lambda page: page.page_no)
