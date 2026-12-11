"""Docling backend: blocks from the assembled Docling document in reading order."""

from pathlib import Path

from docling.datamodel.document import ConversionResult
from docling_core.types.doc.common.content_layer import ContentLayer
from docling_core.types.doc.document import DoclingDocument
from docling_core.types.doc.items.node import DocItem, NodeItem
from docling_core.types.doc.items.picture.picture import PictureItem
from docling_core.types.doc.items.table.table import TableItem
from docling_core.types.doc.items.text import TextItem

from abt_contracts.ir.book import BlockLayout, BlockType, Box
from abt_contracts.ir.extraction import BatchExtraction, ExtractedBlock
from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.errors import LayoutAnalysisError
from abt_extraction.inspect.layout import run_docling
from abt_extraction.layout import ReadingOrder
from abt_extraction.tables import TableRecognizer
from abt_extraction.text import TextComposer

BACKEND_NAME = "docling"
_BBOX_MATCH_DECIMALS = 2
_CONTENT_LAYERS = {ContentLayer.BODY, ContentLayer.FURNITURE}

_RegionKey = tuple[int, tuple[float, float, float, float]]


def _region_key(page_no: int, bbox: tuple[float, float, float, float]) -> _RegionKey:
    """Build a lookup key for a layout region from its page and top-left bbox.

    Args:
        page_no: 1-based page number.
        bbox: ``(x0, y0, x1, y1)`` in top-left page coordinates.

    Returns:
        The page number with the bbox rounded to ``_BBOX_MATCH_DECIMALS``.
    """
    x0, y0, x1, y1 = (round(value, _BBOX_MATCH_DECIMALS) for value in bbox)
    return page_no, (x0, y0, x1, y1)


def _region_confidences(result: ConversionResult) -> dict[_RegionKey, float]:
    """Index layout model confidences of every raw region by page and bbox.

    Args:
        result: Docling conversion result.

    Returns:
        Confidence per region key.

    Raises:
        LayoutAnalysisError: If a page has no layout predictions.
    """
    confidences: dict[_RegionKey, float] = {}
    for page in result.pages:
        if page.predictions.layout is None:
            raise LayoutAnalysisError(f"Page {page.page_no} has no layout predictions")
        for cluster in page.predictions.layout.clusters:
            confidences[_region_key(page.page_no, cluster.bbox.as_tuple())] = cluster.confidence
    return confidences


def _inside_table_or_picture(item: NodeItem, document: DoclingDocument) -> bool:
    """Return whether an item is content nested in a table or picture.

    Captions and footnotes that a table or picture references as its own are not
    considered nested content.

    Args:
        item: Document item.
        document: Document owning the item.

    Returns:
        True when an ancestor is a ``TableItem`` or ``PictureItem``, unless the item is
        a caption or footnote referenced by its direct table or picture parent.
    """
    parent_ref = item.parent
    child = item
    while parent_ref is not None:
        parent = parent_ref.resolve(document)
        if isinstance(parent, TableItem | PictureItem):
            attached = {ref.cref for ref in [*parent.captions, *parent.footnotes]}
            return not (child is item and item.self_ref in attached)
        child = parent
        parent_ref = parent.parent
    return False


class DoclingExtractor:
    """Extractor using Docling parsing, the Heron layout model and XY-cut reading order."""

    name = BACKEND_NAME

    def __init__(self, settings: InspectionSettings) -> None:
        """Create the extractor.

        Args:
            settings: Settings providing the ``layout`` and ``extract`` sections.
        """
        self._settings = settings

    def _to_block(
        self, item: DocItem, document: DoclingDocument, confidences: dict[_RegionKey, float]
    ) -> ExtractedBlock:
        """Convert a Docling document item into an extracted block.

        Args:
            item: Document item with provenance.
            document: Document owning the item.
            confidences: Layout model confidence per raw region key.

        Returns:
            The extracted block.

        Raises:
            LayoutAnalysisError: If the item has no provenance or a provenance box
                matches no raw layout region.
        """
        if not item.prov:
            raise LayoutAnalysisError(f"Document item {item.self_ref} has no provenance")
        boxes: list[Box] = []
        region_confidences: list[float] = []
        for prov in item.prov:
            height = document.pages[prov.page_no].size.height
            bbox = prov.bbox.to_top_left_origin(height).as_tuple()
            key = _region_key(prov.page_no, bbox)
            if key not in confidences:
                raise LayoutAnalysisError(
                    f"Document item {item.self_ref} on page {prov.page_no} matches no layout region"
                )
            boxes.append(Box(page=prov.page_no, bbox=bbox))
            region_confidences.append(confidences[key])
        return ExtractedBlock(
            type=self._settings.extract.label_map[item.label.value],
            text=item.text if isinstance(item, TextItem) else "",
            layout=BlockLayout(boxes=boxes, confidence=min(region_confidences)),
        )

    def extract_pages(self, pdf_path: Path, first_page: int, last_page: int) -> BatchExtraction:
        """Extract blocks in reading order from a page range.

        Items nested in tables or pictures are skipped; page headers and footers are kept.
        Text blocks get styled text with placeholders from the PDF text layer; table blocks
        get their structure recognised by the configured vision-language model.

        Args:
            pdf_path: Path to the PDF file.
            first_page: First 1-based page of the range.
            last_page: Last 1-based page of the range, inclusive.

        Returns:
            The extracted blocks of the range.

        Raises:
            LayoutModelError: If the layout model files or device are unavailable.
            LayoutAnalysisError: If layout analysis fails or an item cannot be mapped
                to a layout region.
            TableRecognitionError: If the table recognition model cannot be called.
        """
        result = run_docling(
            pdf_path, self._settings.layout, first_page, last_page, page_image_scale=None
        )
        confidences = _region_confidences(result)
        document = result.document
        blocks = [
            self._to_block(item, document, confidences)
            for item, _level in document.iterate_items(included_content_layers=_CONTENT_LAYERS)
            if isinstance(item, DocItem) and not _inside_table_or_picture(item, document)
        ]
        blocks = ReadingOrder(self._settings.reading_order).apply(blocks)
        with TextComposer(pdf_path, self._settings.text) as composer:
            blocks = composer.apply(blocks)
        if any(block.type == BlockType.TABLE for block in blocks):
            pages = {page.page_no: page for page in result.pages}
            with TableRecognizer(pdf_path, self._settings.table) as recognizer:
                blocks = [
                    recognizer.recognise(block, pages) if block.type == BlockType.TABLE else block
                    for block in blocks
                ]
        return BatchExtraction(first_page=first_page, last_page=last_page, blocks=blocks)
