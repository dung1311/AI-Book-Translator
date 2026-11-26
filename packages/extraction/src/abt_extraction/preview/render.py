"""Layout preview images: Heron regions drawn on rendered pages."""

from pathlib import Path

from docling.datamodel.base_models import Page
from PIL import Image, ImageDraw, ImageFont

from abt_contracts.ir.inspection import InspectionSettings, PreviewSettings
from abt_extraction.errors import LayoutAnalysisError
from abt_extraction.inspect.inspector import open_pdf
from abt_extraction.inspect.layout import ordered_pages, run_docling
from abt_extraction.preview.palette import LABEL_COLORS

PREVIEW_DIR_NAME = "layout"
_FILE_PREFIX = "page-"
_FILE_SUFFIX = ".png"
_MIN_NUMBER_DIGITS = 3
_OPAQUE = 255
_LABEL_PADDING_PX = 4
_LABEL_TEXT_COLOR = (255, 255, 255, _OPAQUE)


def _draw_regions(
    page: Page,
    page_number: int,
    settings: PreviewSettings,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> Image.Image:
    """Draw every layout region of a page on its rendered image.

    Args:
        page: Docling page with a rendered image and layout predictions.
        page_number: 1-based page number.
        settings: Preview drawing settings.
        font: Font used for region labels.

    Returns:
        The annotated RGB page image.

    Raises:
        LayoutAnalysisError: If the page has no rendered image or no layout predictions.
    """
    rendered = page.get_image(scale=settings.image_scale)
    if rendered is None:
        raise LayoutAnalysisError(f"Page {page_number} has no rendered image")
    if page.predictions.layout is None:
        raise LayoutAnalysisError(f"Page {page_number} has no layout predictions")

    image = rendered.convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    scale = settings.image_scale
    for cluster in page.predictions.layout.clusters:
        color = LABEL_COLORS[cluster.label]
        box = [
            cluster.bbox.l * scale,
            cluster.bbox.t * scale,
            cluster.bbox.r * scale,
            cluster.bbox.b * scale,
        ]
        draw.rectangle(
            box,
            outline=(*color, _OPAQUE),
            fill=(*color, settings.fill_alpha),
            width=settings.box_line_width_px,
        )
        tag = f"{cluster.label.value} {cluster.confidence:.2f}"
        left, top, right, bottom = draw.textbbox((0, 0), tag, font=font)
        tag_height = bottom - top + 2 * _LABEL_PADDING_PX
        tag_top = box[1] - tag_height if box[1] >= tag_height else box[1]
        draw.rectangle(
            [box[0], tag_top, box[0] + right - left + 2 * _LABEL_PADDING_PX, tag_top + tag_height],
            fill=(*color, _OPAQUE),
        )
        draw.text(
            (box[0] + _LABEL_PADDING_PX - left, tag_top + _LABEL_PADDING_PX - top),
            tag,
            fill=_LABEL_TEXT_COLOR,
            font=font,
        )
    return image


def render_layout_preview(pdf_path: Path, settings: InspectionSettings, out_dir: Path) -> Path:
    """Run the layout model on a PDF and write one annotated PNG per page.

    Existing ``page-*.png`` files in the preview directory are removed first.

    Args:
        pdf_path: Path to the PDF file.
        settings: Settings providing the ``layout`` and ``preview`` sections.
        out_dir: Output directory; images are written to ``out_dir / "layout"``.

    Returns:
        The directory containing the written images.

    Raises:
        InvalidPdfError: If the file cannot be opened or is not a PDF.
        EncryptedPdfError: If the PDF requires a password.
        EmptyPdfError: If the PDF has no pages.
        LayoutModelError: If the layout model files or device are unavailable.
        LayoutAnalysisError: If layout analysis fails or a page lacks an image or predictions.
        OSError: If the images cannot be written.
    """
    doc = open_pdf(pdf_path)
    page_count = doc.page_count
    doc.close()

    pages = ordered_pages(
        run_docling(pdf_path, settings.layout, 1, page_count, settings.preview.image_scale)
    )

    preview_dir = out_dir / PREVIEW_DIR_NAME
    preview_dir.mkdir(parents=True, exist_ok=True)
    for stale in preview_dir.glob(f"{_FILE_PREFIX}*{_FILE_SUFFIX}"):
        stale.unlink()

    digits = max(_MIN_NUMBER_DIGITS, len(str(page_count)))
    font = ImageFont.load_default(size=settings.preview.label_font_size_px)
    for index, page in enumerate(pages):
        page_number = index + 1
        image = _draw_regions(page, page_number, settings.preview, font)
        image.save(preview_dir / f"{_FILE_PREFIX}{page_number:0{digits}d}{_FILE_SUFFIX}")
    return preview_dir
