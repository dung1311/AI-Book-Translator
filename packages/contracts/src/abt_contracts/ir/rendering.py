"""Render settings schema."""

from typing import Annotated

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
    page: PageSettings
    fonts: FontSettings
    text: TextStyleSettings
    labels: LabelSettings
