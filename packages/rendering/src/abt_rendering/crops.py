"""Image crops of source PDF regions."""

import base64
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import pymupdf

from abt_contracts.ir.book import Box

_POINTS_PER_INCH = 72
_PNG_DATA_URL_PREFIX = "data:image/png;base64,"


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

    def crop(self, boxes: list[Box], padding_pt: float) -> list[Crop]:
        """Crop the union of the boxes on each page.

        Args:
            boxes: Regions in displayed page coordinates.
            padding_pt: Padding added on every side, in points.

        Returns:
            One crop per page, in order of first appearance.
        """
        unions: dict[int, pymupdf.Rect] = {}
        for box in boxes:
            rect = pymupdf.Rect(box.bbox)
            unions[box.page] = unions[box.page] | rect if box.page in unions else rect
        crops: list[Crop] = []
        for page_number, shown in unions.items():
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
            crops.append(
                Crop(
                    data_url=_PNG_DATA_URL_PREFIX + encoded,
                    width_pt=padded.width,
                    height_pt=padded.height,
                )
            )
        return crops
