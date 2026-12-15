"""OCR of scanned pages and pages with a broken text layer into an invisible text layer."""

from pathlib import Path

import numpy as np
import pymupdf
import regex
from pymupdf import mupdf
from rapidocr import EngineType, ModelType, OCRVersion, RapidOCR
from rapidocr.utils.output import RapidOCROutput

from abt_contracts.ir.inspection import OcrSettings, ScanThresholds
from abt_extraction.errors import OcrModelError
from abt_extraction.inspect.geometry import union_area

_LETTER = regex.compile(r"\p{L}")
_BROKEN_CHAR = regex.compile(r"[\uFFFD\uE000-\uF8E4]|(?![\t\n\r])\p{Cc}|\(cid:\d+\)")
_POINTS_PER_INCH = 72.0
_INVISIBLE = 3
_FONT_NAME = "abt-ocr"


def scanned_pages(doc: pymupdf.Document, thresholds: ScanThresholds) -> list[int]:
    """Return the pages that are images without a usable text layer.

    A page qualifies when images cover at least ``min_image_coverage`` of it and its
    text layer has fewer than ``max_visible_chars`` letters.

    Args:
        doc: Open PDF.
        thresholds: Scanned page thresholds.

    Returns:
        Sorted 0-based page indexes.
    """
    pages: list[int] = []
    for index in range(doc.page_count):
        page = doc[index]
        if len(_LETTER.findall(str(page.get_text()))) >= thresholds.max_visible_chars:
            continue
        area = page.rect.width * page.rect.height
        boxes = [tuple(pymupdf.Rect(info["bbox"]) & page.rect) for info in page.get_image_info()]
        if area and union_area(boxes) / area >= thresholds.min_image_coverage:
            pages.append(index)
    return pages


def broken_text_pages(doc: pymupdf.Document, thresholds: ScanThresholds) -> list[int]:
    """Return the pages whose text layer does not decode to readable text.

    A page qualifies when its text layer has at least ``min_broken_chars``
    characters and at least ``min_broken_ratio`` of them are replacement characters,
    private-use characters below the Adobe Symbol range U+F8E5 to U+F8FF, control
    characters other than tab and line breaks, or ``(cid:N)`` codes.

    Args:
        doc: Open PDF.
        thresholds: Scanned page thresholds.

    Returns:
        Sorted 0-based page indexes.
    """
    pages: list[int] = []
    for index in range(doc.page_count):
        text = str(doc[index].get_text())
        if len(text) < thresholds.min_broken_chars:
            continue
        broken = sum(len(match) for match in _BROKEN_CHAR.findall(text))
        if broken / len(text) >= thresholds.min_broken_ratio:
            pages.append(index)
    return pages


def _flatten(page: pymupdf.Page, dpi: int) -> np.ndarray:
    """Replace the content of a page with its rendered image.

    The text layer is removed and the rendering is drawn over the remaining images
    and vector graphics.

    Args:
        page: Page to flatten.
        dpi: Resolution of the rendering.

    Returns:
        The rendering as an RGB image array.
    """
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    page.add_redact_annot(page.rect)
    page.apply_redactions(
        images=mupdf.PDF_REDACT_IMAGE_NONE,
        graphics=mupdf.PDF_REDACT_LINE_ART_NONE,
        text=mupdf.PDF_REDACT_TEXT_REMOVE,
    )
    page.insert_image(page.rect, pixmap=pix)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)


def _engine(settings: OcrSettings) -> RapidOCR:
    """Create the RapidOCR engine from local model files.

    Args:
        settings: OCR settings.

    Returns:
        The engine.

    Raises:
        OcrModelError: If a model file is missing or the settings name unknown models.
    """
    model_dir = Path(settings.model_dir)
    files = {
        "Det.model_path": settings.det_model,
        "Rec.model_path": settings.rec_model,
        "Rec.rec_keys_path": settings.rec_keys,
        "Cls.model_path": settings.cls_model,
    }
    paths = {key: model_dir / name for key, name in files.items()}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise OcrModelError(f"OCR model files not found: {', '.join(missing)}")
    try:
        version = OCRVersion(settings.ocr_version)
        model_type = ModelType(settings.model_type)
    except ValueError as exc:
        raise OcrModelError(f"Unknown OCR model: {exc}") from exc
    params: dict[str, object] = {
        "Global.log_level": "warning",
        "Global.text_score": settings.min_text_score,
        "Det.engine_type": EngineType.TORCH,
        "Det.ocr_version": version,
        "Det.model_type": model_type,
        "Rec.engine_type": EngineType.TORCH,
        "Rec.ocr_version": version,
        "Rec.model_type": model_type,
        "Cls.engine_type": EngineType.TORCH,
        "EngineConfig.torch.use_cuda": settings.device == "cuda",
        **{key: str(path) for key, path in paths.items()},
    }
    try:
        return RapidOCR(params=params)
    except Exception as exc:
        raise OcrModelError(f"Cannot load the OCR models: {exc}") from exc


def _page_image(page: pymupdf.Page, dpi: int) -> np.ndarray:
    """Render a page as an RGB image array.

    Args:
        page: Page to render.
        dpi: Resolution.

    Returns:
        Array of shape ``(height, width, 3)``.
    """
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)


def _write_line(page: pymupdf.Page, rect: pymupdf.Rect, text: str, font: pymupdf.Font) -> None:
    """Write one invisible text line filling a rectangle of the page.

    The font size makes the line's ascender-to-descender height equal the rectangle
    height, and the line is scaled horizontally to the rectangle width.

    Args:
        page: Page to write on.
        rect: Line rectangle in unrotated page coordinates.
        text: Line text.
        font: Font of the text layer.
    """
    size = rect.height / (font.ascender - font.descender)
    width = font.text_length(text, fontsize=size)
    if size <= 0 or width <= 0:
        return
    origin = pymupdf.Point(rect.x0, rect.y1 + font.descender * size)
    page.insert_text(
        origin,
        text,
        fontsize=size,
        fontname=_FONT_NAME,
        render_mode=_INVISIBLE,
        morph=(origin, pymupdf.Matrix(rect.width / width, 1)),
    )


def add_text_layer(
    pdf_path: Path, out_path: Path, settings: OcrSettings, thresholds: ScanThresholds
) -> list[int]:
    """Write a copy of a PDF whose scanned pages carry an invisible OCR text layer.

    Pages with a broken text layer are first flattened into their rendered image, so
    they are read like scanned pages. Nothing is written when the PDF has no such
    page.

    Args:
        pdf_path: Source PDF.
        out_path: Path of the copy.
        settings: OCR settings.
        thresholds: Scanned page thresholds.

    Returns:
        1-based numbers of the pages that were read with OCR.

    Raises:
        OcrModelError: If the models or the font file are unavailable.
    """
    doc = pymupdf.open(pdf_path)
    try:
        broken = set(broken_text_pages(doc, thresholds))
        pages = sorted(broken.union(scanned_pages(doc, thresholds)))
        if not pages:
            return []
        font_file = Path(settings.font_file)
        if not font_file.is_file():
            raise OcrModelError(f"OCR text layer font not found: {font_file}")
        font = pymupdf.Font(fontfile=str(font_file))
        engine = _engine(settings)
        scale = _POINTS_PER_INCH / settings.dpi
        for index in pages:
            page = doc[index]
            image = (
                _flatten(page, settings.dpi) if index in broken else _page_image(page, settings.dpi)
            )
            page.insert_font(fontname=_FONT_NAME, fontfile=str(font_file))
            output = engine(image)
            if not isinstance(output, RapidOCROutput) or output.boxes is None or not output.txts:
                continue
            to_page = pymupdf.Matrix(scale, scale) * page.derotation_matrix
            for box, text in zip(output.boxes, output.txts, strict=True):
                xs = [float(point[0]) for point in box]
                ys = [float(point[1]) for point in box]
                rect = pymupdf.Rect(min(xs), min(ys), max(xs), max(ys)) * to_page
                if text.strip():
                    _write_line(page, rect, text, font)
        doc.save(out_path, garbage=3, deflate=True)
        return [index + 1 for index in pages]
    finally:
        doc.close()
