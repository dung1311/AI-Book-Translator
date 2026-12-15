"""Render settings schema."""

from typing import Annotated, Literal

from pydantic import Field

from abt_contracts.ir.common import StrictModel

PositiveFloat = Annotated[float, Field(gt=0.0)]
FontList = Annotated[list[str], Field(min_length=1)]


class PageSettings(StrictModel):
    """CSS page box settings.

    Attributes:
        size: CSS ``@page`` size value.
        margin: CSS ``@page`` margin value.
    """

    size: str
    margin: str


class FontSettings(StrictModel):
    """Font families in order of preference.

    Attributes:
        body: Body text families.
        heading: Heading families.
        mono: Code families.
    """

    body: FontList
    heading: FontList
    mono: FontList


class TextStyleSettings(StrictModel):
    """Body text metrics.

    Attributes:
        font_size_pt: Body font size in points.
        line_height: Line height relative to the font size.
    """

    font_size_pt: PositiveFloat
    line_height: PositiveFloat


class LabelSettings(StrictModel):
    """User-visible labels in the target language.

    Attributes:
        untranslated: Label shown on blocks whose translation failed.
        review_title: Title of the review page.
        source_column: Header of the source column.
        translation_column: Header of the translation column.
        status_column: Header of the status column.
        contents: Title of the table of contents.
    """

    untranslated: str
    review_title: str
    source_column: str
    translation_column: str
    status_column: str
    contents: str


class RenderSettings(StrictModel):
    """Settings of the render step.

    Attributes:
        image_dpi: Resolution of images cropped from the source PDF.
        inline_math_scale: Height of inline formula images relative to their source
            height.
        inline_math_padding_pt: Padding around inline formula crops in points.
        figure_padding_pt: Padding around figure and equation crops in points.
        original_image_min_cover: Share of a figure region, and of the image's own
            box, that one embedded raster image must cover for the figure to use the
            image's original bytes instead of a crop.
        figure_row_min_overlap: Vertical overlap, relative to the shorter figure, from
            which consecutive figures of one page that do not overlap horizontally are
            placed on one row.
        figure_row_gap_pt: Horizontal space between the figures of a row in points.
        toc_min_headings: Number of headings listed in the table of contents from which
            the book starts with one.
        chapter_break_min_pages: Average source pages per chapter from which every
            chapter starts on a new page.
        list_bullet: Regex of a bullet sign, with the spaces after it, at the start of
            a list item; the sign is removed and the list draws its own bullet.
        list_number: Regex of a number or letter label at the start of a list item,
            matched against the item HTML; the label is kept and the list draws no
            bullet for the item.
        attribution: Regex matching the start of a paragraph that attributes the
            paragraph before it, such as ``—Author``; it stays on the page of that
            paragraph.
        running_style: Page footer of the book: ``book`` puts the page number and
            chapter title at the outer bottom corner of left pages and the section title
            and page number at the outer bottom corner of right pages, with only the
            page number on the first page of a chapter; ``centered`` puts the current
            heading at the top centre and the page number at the bottom centre.
        page: Page box settings.
        fonts: Font families.
        text: Body text metrics.
        labels: User-visible labels.
    """

    image_dpi: Annotated[int, Field(ge=36, le=600)]
    inline_math_scale: PositiveFloat
    inline_math_padding_pt: Annotated[float, Field(ge=0.0)]
    figure_padding_pt: Annotated[float, Field(ge=0.0)]
    original_image_min_cover: Annotated[float, Field(gt=0.0, le=1.0)]
    figure_row_min_overlap: Annotated[float, Field(gt=0.0, le=1.0)]
    figure_row_gap_pt: Annotated[float, Field(ge=0.0)]
    toc_min_headings: Annotated[int, Field(ge=1)]
    chapter_break_min_pages: Annotated[float, Field(gt=0.0)]
    list_bullet: str
    list_number: str
    attribution: str
    running_style: Literal["book", "centered"]
    page: PageSettings
    fonts: FontSettings
    text: TextStyleSettings
    labels: LabelSettings
