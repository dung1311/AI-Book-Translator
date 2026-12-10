"""Review, glossary and export endpoints of a translated book."""

import dataclasses
import json
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from abt_api.container import Services, services
from abt_api.errors import ConflictError
from abt_api.jobs import QA_FILE_NAME, Task, TaskKind
from abt_api.schemas import (
    AffectedOut,
    BlockEdit,
    BlockOut,
    BlockTranslationOut,
    BoxOut,
    CellOut,
    ChoiceOut,
    DocumentOut,
    ExportIn,
    ExportInfo,
    MarkOut,
    PreviewOut,
    QaOut,
    RevisionOut,
    TermIn,
    TermOut,
    TermSave,
)
from abt_api.services.documents import counts, now
from abt_api.services.export import ExportOptions
from abt_api.services.glossary import affected_blocks
from abt_api.services.review import find_block
from abt_contracts.ir.book import FootnoteRefMark, LinkMark, Mark
from abt_contracts.ir.translation import RenderBlock

router = APIRouter(prefix="/api/books/{book_id}")

ServicesDep = Annotated[Services, Depends(services)]

_PNG_MEDIA = "image/png"
_RETRANSLATE_NOTE = "Dịch lại đoạn"
_TERM_NOTE = "Thuật ngữ: {source} → {target}"


def _mark_out(mark: Mark) -> MarkOut:
    """Convert a mark into its API model."""
    if isinstance(mark, FootnoteRefMark):
        return MarkOut(kind=mark.kind, label=mark.label)
    if isinstance(mark, LinkMark):
        return MarkOut(kind=mark.kind, href=mark.href)
    return MarkOut(kind=mark.kind)


def _block_out(block: RenderBlock, manual: set[str]) -> BlockOut:
    """Convert a render block into its API model."""
    translation = block.translation
    source_cells = (
        None
        if block.table is None
        else [
            [
                CellOut(
                    text=cell.text,
                    header=cell.header,
                    row_span=cell.row_span,
                    col_span=cell.col_span,
                )
                for cell in row
            ]
            for row in block.table.rows
        ]
    )
    return BlockOut(
        id=block.id,
        type=block.type.value,
        boxes=[BoxOut(page=box.page, bbox=box.bbox) for box in block.layout.boxes],
        source=block.text,
        source_cells=source_cells,
        marks={name: _mark_out(mark) for name, mark in block.marks.items()},
        footnote_label=block.footnote_label,
        status=translation.status.value,
        translation=translation.text,
        cells=translation.cells,
        review=translation.review,
        error=translation.error,
        manual=block.id in manual,
    )


def _translation_out(app: Services, book_id: str, block_id: str) -> BlockTranslationOut:
    """Return the current translation of a block."""
    block = find_block(app.review.document(book_id), block_id)
    translation = block.translation
    return BlockTranslationOut(
        status=translation.status.value,
        translation=translation.text,
        cells=translation.cells,
        review=translation.review,
        error=translation.error,
        manual=block_id in app.review.manual_blocks(book_id),
    )


@router.get("/document")
def document(app: ServicesDep, book_id: str) -> DocumentOut:
    """Return the source and translation of every block of a book."""
    book = app.book(book_id)
    rendered = app.review.document(book_id)
    manual = app.review.manual_blocks(book_id)
    return DocumentOut(
        book=app.book_out(book, now()),
        page_count=rendered.page_count,
        blocks=[_block_out(block, manual) for block in rendered.blocks],
    )


@router.put("/blocks/{block_id}")
def edit_block(
    app: ServicesDep, book_id: str, block_id: str, request: BlockEdit
) -> BlockTranslationOut:
    """Store a manual translation of a block."""
    app.book(book_id)
    app.review.edit(book_id, block_id, request.text)
    return _translation_out(app, book_id, block_id)


@router.post("/blocks/{block_id}/retranslate")
def retranslate_block(app: ServicesDep, book_id: str, block_id: str) -> BlockTranslationOut:
    """Translate one block again with the model."""
    book = app.book(book_id)
    if app.runner.is_busy(book_id):
        raise ConflictError("Wait until the running job of this book finishes")
    app.review.retranslate(book, block_id, _RETRANSLATE_NOTE)
    return _translation_out(app, book_id, block_id)


@router.get("/blocks/{block_id}/history")
def block_history(app: ServicesDep, book_id: str, block_id: str) -> list[RevisionOut]:
    """Return the revisions of a block, newest first."""
    app.book(book_id)
    return [
        RevisionOut(
            id=row.id,
            kind=row.kind,
            previous_text=row.previous_text,
            text=row.text,
            note=row.note,
            created_at=row.created_at,
        )
        for row in app.review.history(book_id, block_id)
    ]


@router.get("/blocks/{block_id}/image.png")
def block_image(app: ServicesDep, book_id: str, block_id: str) -> Response:
    """Return a figure or equation block cropped from the source PDF."""
    return Response(app.review.block_image(book_id, block_id), media_type=_PNG_MEDIA)


@router.get("/blocks/{block_id}/marks/{mark_name}.png")
def mark_image(app: ServicesDep, book_id: str, block_id: str, mark_name: str) -> Response:
    """Return an inline formula cropped from the source PDF."""
    return Response(app.review.mark_image(book_id, block_id, mark_name), media_type=_PNG_MEDIA)


@router.get("/glossary")
def glossary(app: ServicesDep, book_id: str) -> list[TermOut]:
    """Return the glossary of a book with the number of blocks containing each term."""
    app.book(book_id)
    terms = app.glossary.terms(book_id)
    files = app.layout.book(book_id)
    rendered = app.review.document(book_id) if files.render_ir.exists() else None
    return [
        TermOut(
            id=term.id,
            source=term.source,
            target=term.target,
            block_count=0
            if rendered is None
            else len(affected_blocks(rendered, term.source, set())),
        )
        for term in terms
    ]


@router.post("/glossary/preview")
def preview_term(app: ServicesDep, book_id: str, request: TermIn) -> PreviewOut:
    """Return the blocks a glossary term affects."""
    app.book(book_id)
    manual = app.review.manual_blocks(book_id)
    found = affected_blocks(app.review.document(book_id), request.source.strip(), manual)
    return PreviewOut(
        total=len(found),
        manual=sum(block.manual for block in found),
        blocks=[AffectedOut(**dataclasses.asdict(block)) for block in found],
    )


@router.post("/glossary")
def save_term(app: ServicesDep, book_id: str, request: TermSave) -> TermOut:
    """Save a glossary term and optionally retranslate the blocks it affects.

    Manually edited blocks are not retranslated.
    """
    app.book(book_id)
    if request.retranslate and app.runner.is_busy(book_id):
        raise ConflictError("Wait until the running job of this book finishes")
    term = app.glossary.save(book_id, request.source, request.target)
    found = affected_blocks(
        app.review.document(book_id), term.source, app.review.manual_blocks(book_id)
    )
    if request.retranslate:
        targets = tuple(block.block_id for block in found if not block.manual)
        if targets:
            note = _TERM_NOTE.format(source=term.source, target=term.target)
            app.runner.submit(Task(book_id, TaskKind.RETRANSLATE, targets, note))
    return TermOut(id=term.id, source=term.source, target=term.target, block_count=len(found))


@router.delete("/glossary/{term_id}", status_code=204)
def delete_term(app: ServicesDep, book_id: str, term_id: int) -> None:
    """Delete a glossary term; existing translations are kept."""
    app.book(book_id)
    app.glossary.delete(book_id, term_id)


def _read_qa(app: Services, book_id: str) -> QaOut | None:
    """Return the last quality report of a book, or ``None`` before the first render."""
    path = app.layout.book(book_id).export_dir / QA_FILE_NAME
    if not path.exists():
        return None
    return QaOut.model_validate(json.loads(path.read_text(encoding="utf-8")))


@router.get("/export")
def export_info(app: ServicesDep, book_id: str) -> ExportInfo:
    """Return the Export PDF choices and the last quality report of a book."""
    app.book(book_id)
    choices = app.settings.render
    total = counts(app.review.document(book_id))
    return ExportInfo(
        profiles=[ChoiceOut(key=key, label=p.label) for key, p in choices.profiles.items()],
        paper_sizes=[ChoiceOut(key=key, label=p.label) for key, p in choices.paper_sizes.items()],
        body_fonts=choices.body_fonts,
        default_profile=choices.default_profile,
        default_paper=choices.default_paper,
        profile_metrics={
            key: {"font_size_pt": p.font_size_pt, "margin": p.margin}
            for key, p in choices.profiles.items()
        },
        review_count=total.review,
        failed_count=total.failed,
        qa=_read_qa(app, book_id),
        has_output=app.layout.book(book_id).book_pdf.exists(),
    )


@router.post("/export")
def export(app: ServicesDep, book_id: str, request: ExportIn) -> QaOut:
    """Render the book with the chosen layout and return the quality report."""
    app.book(book_id)
    if app.runner.is_busy(book_id):
        raise ConflictError("Wait until the running job of this book finishes")
    files = app.review.files(book_id)
    options = ExportOptions(
        profile=request.profile,
        paper=request.paper,
        body_font=request.body_font,
        font_size_pt=request.font_size_pt,
        margin=request.margin.strip() if request.margin else None,
    )
    report = app.exporter.export(app.review.document(book_id), files, options)
    (files.export_dir / QA_FILE_NAME).write_text(
        json.dumps(dataclasses.asdict(report), ensure_ascii=False), encoding="utf-8"
    )
    return QaOut(**dataclasses.asdict(report))
