"""Images of source PDF regions: crops, or original embedded images of figures."""

import base64
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import pymupdf

from abt_contracts.ir.book import Box

_POINTS_PER_INCH = 72
_PNG_DATA_URL_PREFIX = "data:image/png;base64,"
_ORIGINAL_TYPES = {"jpeg": "image/jpeg", "png": "image/png"}
_MAX_COMPONENTS = 3


@dataclass(frozen=True)
class Crop:
    """PNG crop of a page region.

    Attributes:
        data_url: PNG image as a ``data:`` URL.
        width_pt: Width of the cropped region in points.
        height_pt: Height of the cropped region in points.
    """

    data_url: str
    width_pt: float
    height_pt: float


class PdfCropper:
    """Render rectangular regions of a PDF as PNG images."""

    def __init__(self, pdf_path: Path, dpi: int) -> None:
        """Open the PDF.

        Args:
            pdf_path: Source PDF path.
            dpi: Render resolution.
        """
        self._doc = pymupdf.open(pdf_path)
        self._zoom = dpi / _POINTS_PER_INCH

    def __enter__(self) -> "PdfCropper":
        """Return the cropper for use in a ``with`` block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the PDF."""
        self._doc.close()

    def figure(self, boxes: list[Box], padding_pt: float, min_cover: float) -> list[Crop]:
        """Return the images of a figure, one per page.

        A page region that is a single embedded JPEG or PNG image, drawn without
        rotation, transparency mask or text on top, gives the image's original bytes
        at its displayed size; other regions are cropped like :meth:`crop`.

        Args:
            boxes: Regions in displayed page coordinates.
            padding_pt: Padding of cropped regions, in points.
            min_cover: Share of the region and of the image box the image must cover.

        Returns:
            One image per page, in order of first appearance.
        """
        crops: list[Crop] = []
        for page_number, shown in self._unions(boxes).items():
            original = self._original(page_number, shown, min_cover)
            crops.append(
                original
                if original is not None
                else self._crop_region(page_number, shown, padding_pt)
            )
        return crops

    def _original(self, page_number: int, shown: pymupdf.Rect, min_cover: float) -> Crop | None:
        """Return the original image filling a region, or ``None`` when there is none."""
        page = self._doc.load_page(page_number - 1)
        region = (shown * page.derotation_matrix).normalize()
        if region.is_empty or page.get_text("words", clip=region):
            return None
        matches = []
        for info in page.get_image_info(xrefs=True):
            bbox = pymupdf.Rect(info["bbox"])
            overlap = bbox & region
            if overlap.is_empty or bbox.is_empty:
                continue
            if (
                overlap.get_area() >= min_cover * region.get_area()
                and overlap.get_area() >= min_cover * bbox.get_area()
            ):
                matches.append((info, bbox))
        if len(matches) != 1:
            return None
        info, bbox = matches[0]
        a, b, c, d, _e, _f = info["transform"]
        if info["xref"] <= 0 or b != 0 or c != 0 or a <= 0 or d <= 0:
            return None
        image = self._doc.extract_image(info["xref"])
        mime = _ORIGINAL_TYPES.get(image.get("ext", ""))
        if mime is None or image.get("smask") or image.get("colorspace", 0) > _MAX_COMPONENTS:
            return None
        displayed = (bbox * page.rotation_matrix).normalize()
        encoded = base64.b64encode(image["image"]).decode("ascii")
        return Crop(
            data_url=f"data:{mime};base64,{encoded}",
            width_pt=displayed.width,
            height_pt=displayed.height,
        )

    @staticmethod
    def _unions(boxes: list[Box]) -> dict[int, pymupdf.Rect]:
        """Return the union of the boxes on each page, in order of first appearance."""
        unions: dict[int, pymupdf.Rect] = {}
        for box in boxes:
            rect = pymupdf.Rect(box.bbox)
            unions[box.page] = unions[box.page] | rect if box.page in unions else rect
        return unions

    def _crop_region(self, page_number: int, shown: pymupdf.Rect, padding_pt: float) -> Crop:
        """Render a padded page region as a PNG image."""
        page = self._doc.load_page(page_number - 1)
        padded = pymupdf.Rect(
            shown.x0 - padding_pt,
            shown.y0 - padding_pt,
            shown.x1 + padding_pt,
            shown.y1 + padding_pt,
        )
        clip = (padded * page.derotation_matrix).normalize() & page.cropbox
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(self._zoom, self._zoom), clip=clip)
        encoded = base64.b64encode(pixmap.tobytes("png")).decode("ascii")
        return Crop(
            data_url=_PNG_DATA_URL_PREFIX + encoded,
            width_pt=padded.width,
            height_pt=padded.height,
        )

    def crop(self, boxes: list[Box], padding_pt: float) -> list[Crop]:
        """Crop the union of the boxes on each page.

        Args:
            boxes: Regions in displayed page coordinates.
            padding_pt: Padding added on every side, in points.

        Returns:
            One crop per page, in order of first appearance.
        """
        return [
            self._crop_region(page_number, shown, padding_pt)
            for page_number, shown in self._unions(boxes).items()
        ]
