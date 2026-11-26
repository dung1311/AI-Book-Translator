"""Colour palette for layout region labels."""

from docling_core.types.doc.labels import DocItemLabel

Rgb = tuple[int, int, int]

LABEL_COLORS: dict[DocItemLabel, Rgb] = {
    DocItemLabel.CAPTION: (148, 0, 211),
    DocItemLabel.CHART: (46, 139, 87),
    DocItemLabel.FOOTNOTE: (105, 105, 105),
    DocItemLabel.FORMULA: (184, 134, 11),
    DocItemLabel.LIST_ITEM: (0, 139, 139),
    DocItemLabel.PAGE_FOOTER: (128, 128, 0),
    DocItemLabel.PAGE_HEADER: (112, 128, 144),
    DocItemLabel.PICTURE: (34, 139, 34),
    DocItemLabel.SECTION_HEADER: (255, 140, 0),
    DocItemLabel.TABLE: (199, 21, 133),
    DocItemLabel.TEXT: (30, 144, 255),
    DocItemLabel.TITLE: (220, 20, 60),
    DocItemLabel.DOCUMENT_INDEX: (139, 69, 19),
    DocItemLabel.CODE: (72, 61, 139),
    DocItemLabel.CHECKBOX_SELECTED: (0, 128, 0),
    DocItemLabel.CHECKBOX_UNSELECTED: (178, 34, 34),
    DocItemLabel.FORM: (75, 0, 130),
    DocItemLabel.KEY_VALUE_REGION: (210, 105, 30),
    DocItemLabel.GRADING_SCALE: (95, 158, 160),
    DocItemLabel.HANDWRITTEN_TEXT: (219, 112, 147),
    DocItemLabel.EMPTY_VALUE: (169, 169, 169),
    DocItemLabel.PARAGRAPH: (65, 105, 225),
    DocItemLabel.REFERENCE: (70, 130, 180),
    DocItemLabel.FIELD_REGION: (153, 50, 204),
    DocItemLabel.FIELD_HEADING: (255, 99, 71),
    DocItemLabel.FIELD_ITEM: (60, 179, 113),
    DocItemLabel.FIELD_KEY: (218, 165, 32),
    DocItemLabel.FIELD_VALUE: (100, 149, 237),
    DocItemLabel.FIELD_HINT: (188, 143, 143),
    DocItemLabel.MARKER: (255, 20, 147),
    DocItemLabel.TRACK: (0, 100, 0),
}

_missing = set(DocItemLabel) - set(LABEL_COLORS)
if _missing:
    raise RuntimeError(f"No preview colour defined for labels: {sorted(m.value for m in _missing)}")
