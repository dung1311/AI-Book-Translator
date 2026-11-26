"""Table structure recognition with a vision-language model."""

import logging
from pathlib import Path
from types import TracebackType

import pymupdf
from docling.datamodel.base_models import Page
from docling_core.types.doc.base import BoundingBox, CoordOrigin

from abt_contracts.ir.book import Box, TableCell, TableContent
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import TableSettings
from abt_extraction.errors import LayoutAnalysisError
from abt_extraction.tables.html_table import InvalidTableHtmlError, parse_table_html
from abt_extraction.tables.verify import TextAgreement, measure_agreement
from abt_extraction.tables.vlm_client import VlmClient

_LOGGER = logging.getLogger(__name__)
_PNG = "png"


class TableRecognizer:
    """Recognise table structure from cropped page images and verify it against the PDF."""

    def __init__(self, pdf_path: Path, settings: TableSettings) -> None:
        """Open the PDF for cropping and create the model client.

        Args:
            pdf_path: Path to the PDF file.
            settings: Table recognition settings.
        """
        self._settings = settings
        self._doc = pymupdf.open(pdf_path)
        self._client = VlmClient(settings.vlm)

    def __enter__(self) -> "TableRecognizer":
        """Return the recognizer for use in a ``with`` block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the PDF and the model client."""
        self._client.close()
        self._doc.close()

    def _crop_png(self, box: Box) -> bytes:
        """Render the region of a box, with padding, as a PNG image.

        Args:
            box: Region in displayed page coordinates.

        Returns:
            PNG bytes of the padded region.
        """
        page = self._doc.load_page(box.page - 1)
        pad = self._settings.crop_padding_pt
        x0, y0, x1, y1 = box.bbox
        displayed = pymupdf.Rect(x0 - pad, y0 - pad, x1 + pad, y1 + pad) & page.rect
        clip = displayed * page.derotation_matrix
        return page.get_pixmap(dpi=self._settings.image_dpi, clip=clip).tobytes(_PNG)

    def _pdf_words(self, box: Box, pages: dict[int, Page]) -> list[str]:
        """Return the PDF words lying inside a box.

        Args:
            box: Region in displayed page coordinates.
            pages: Docling pages with parsed data, keyed by page number.

        Returns:
            Texts of word cells whose overlap with the box reaches ``word_overlap_ratio``.

        Raises:
            LayoutAnalysisError: If the page has no parsed data.
        """
        parsed = pages[box.page].parsed_page
        if parsed is None:
            raise LayoutAnalysisError(f"Page {box.page} has no parsed data")
        x0, y0, x1, y1 = box.bbox
        region = BoundingBox(l=x0, t=y0, r=x1, b=y1, coord_origin=CoordOrigin.TOPLEFT)
        return [
            cell.text
            for cell in parsed.word_cells
            if cell.rect.to_bounding_box().intersection_over_self(region)
            >= self._settings.word_overlap_ratio
        ]

    def recognise(self, block: ExtractedBlock, pages: dict[int, Page]) -> ExtractedBlock:
        """Recognise the structure of a table block and attach it to the block.

        Each box of the block is sent as a separate image and the resulting rows are
        concatenated. When the reply is not a valid table, the table is stored empty
        and unverified. Unverified tables get ``confidence = min(confidence, precision,
        recall)`` and a warning is logged.

        Args:
            block: Block of type ``table``.
            pages: Docling pages with parsed data, keyed by page number.

        Returns:
            A copy of the block with ``table`` set.

        Raises:
            TableRecognitionError: If the model cannot be called or its response is malformed.
            LayoutAnalysisError: If a page of the block has no parsed data.
        """
        rows: list[list[TableCell]] = []
        pdf_words: list[str] = []
        problem: str | None = None
        for box in block.layout.boxes:
            pdf_words.extend(self._pdf_words(box, pages))
            reply = self._client.describe_png(self._crop_png(box))
            try:
                rows.extend(parse_table_html(reply))
            except InvalidTableHtmlError as exc:
                problem = f"invalid table HTML on page {box.page}: {exc}"

        if problem is None:
            agreement = measure_agreement(rows, pdf_words)
        else:
            rows = []
            agreement = TextAgreement(precision=0.0, recall=0.0)
        verified = (
            problem is None
            and agreement.precision >= self._settings.min_precision
            and agreement.recall >= self._settings.min_recall
        )
        confidence = block.layout.confidence
        if not verified:
            confidence = min(confidence, agreement.precision, agreement.recall)
            _LOGGER.warning(
                "Unverified table on page %d: %s (precision=%.2f, recall=%.2f)",
                block.layout.boxes[0].page,
                problem or "text differs from the PDF text layer",
                agreement.precision,
                agreement.recall,
            )
        return block.model_copy(
            update={
                "table": TableContent(
                    rows=rows,
                    verified=verified,
                    precision=agreement.precision,
                    recall=agreement.recall,
                ),
                "layout": block.layout.model_copy(update={"confidence": confidence}),
            }
        )
