"""Review, glossary and export endpoints of a translated book."""

import dataclasses
from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from abt_api.container import Services, services
from abt_api.schemas import (
    AffectedOut,
    BlockEdit,
    BlockOut,
    BlockTranslationOut,
    BoxOut,
    CellOut,
    ChoiceOut,
    DecisionOut,
    DocumentOut,
    ExportIn,
    ExportInfo,
    MarkOut,
    PreviewOut,
    ProposalDecision,
    ProposalOut,
    QaOut,
    RevisionOut,
    TermIn,
    TermOut,
    TermSave,
)
from abt_contracts.events import API_ORIGIN
from abt_contracts.ir.book import FootnoteRefMark, LinkMark, Mark
from abt_contracts.ir.translation import (
    BlockTranslation,
    RenderBlock,
    RenderDocument,
    TranslationStatus,
)
from abt_library.errors import ConflictError, InvalidRequestError
from abt_library.services.documents import counts, now
from abt_library.services.export import ExportOptions
from abt_library.services.glossary import affected_blocks, term_block_counts
from abt_library.services.proposals import Proposal
from abt_library.services.review import find_block
from abt_rendering.layout import figure_rows
from abt_rendering.tex import math_segments
from abt_storage.models import Book, GlossaryTerm, Render
from abt_translation.prompts import plain_text
from abt_translation.settings import load_translation_settings

router = APIRouter(prefix="/api/books/{book_id}")

ServicesDep = Annotated[Services, Depends(services)]

_PNG_MEDIA = "image/png"
_RETRANSLATE_NOTE = "Dịch lại đoạn"
_FAILED_NOTE = "Dịch lại đoạn lỗi"
_TERM_NOTE = "Thuật ngữ: {source} → {target}"


def _mark_out(mark: Mark) -> MarkOut:
    """Convert a mark into its API model."""
    if isinstance(mark, FootnoteRefMark):
        return MarkOut(kind=mark.kind, label=mark.label)
    if isinstance(mark, LinkMark):
        return MarkOut(kind=mark.kind, href=mark.href)
    return MarkOut(kind=mark.kind)


def _cell_math(block: RenderBlock) -> dict[str, str]:
    """Return the HTML of the LaTeX math segments in the source and translated cells."""
    if block.table is None:
        return {}
    texts = [cell.text for row in block.table.rows for cell in row]
    texts += [text for row in block.translation.cells or [] for text in row]
    return math_segments(texts)


def _block_out(block: RenderBlock, manual: set[str], row_with_previous: bool) -> BlockOut:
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
        row_with_previous=row_with_previous,
        math=_cell_math(block),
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
        math=_cell_math(block),
    )


@router.get("/document")
def document(app: ServicesDep, book_id: str) -> DocumentOut:
    """Return the source and translation of every block of a book."""
    book = app.book(book_id)
    rendered = app.review.document(book_id)
    manual = app.review.manual_blocks(book_id)
    min_overlap = app.review.render_settings.figure_row_min_overlap
    blocks = [
        _block_out(block, manual, index > 0)
        for row in figure_rows(rendered.blocks, min_overlap)
        for index, block in enumerate(row)
    ]
    return DocumentOut(
        book=app.book_out(book, now()), page_count=rendered.page_count, blocks=blocks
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
async def retranslate_block(app: ServicesDep, book_id: str, block_id: str) -> BlockTranslationOut:
    """Translate one block again with the model and wait for the result."""
    book = app.book(book_id)
    find_block(app.review.document(book_id), block_id)
    await app.jobs.retranslate_block(book, block_id, _RETRANSLATE_NOTE)
    return await run_in_threadpool(_translation_out, app, book_id, block_id)


@router.post("/retranslate-failed", status_code=202)
async def retranslate_failed(app: ServicesDep, book_id: str) -> int:
    """Start translating every failed block of a book again.

    Returns:
        Number of blocks sent.

    Raises:
        InvalidRequestError: If the book has no failed block.
        ConflictError: If the book's pipeline is running.
    """
    book = app.book(book_id)
    failed = [
        block.id
        for block in app.review.document(book_id).blocks
        if block.translation.status == TranslationStatus.FAILED
    ]
    if not failed:
        raise InvalidRequestError("The book has no failed block")
    await app.jobs.start_revision(book, failed, _FAILED_NOTE, propose=False)
    return len(failed)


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


@cache
def _term_suffixes() -> dict[str, str]:
    """Return the configured word endings of glossary terms per source language."""
    return load_translation_settings(None).term_suffixes


def term_suffix(book: Book) -> str:
    """Return the regex of word endings a glossary term of a book may carry."""
    return _term_suffixes().get(book.source_lang, "")


def term_out(term: GlossaryTerm, rendered: RenderDocument | None, suffix: str) -> TermOut:
    """Convert a glossary term into its API model with its affected block count."""
    return TermOut(
        id=term.id,
        source=term.source,
        target=term.target,
        kind=term.kind,
        origin=term.origin,
        block_count=0
        if rendered is None
        else len(affected_blocks(rendered, term.source, set(), suffix)),
    )


def glossary_out(app: Services, book: Book) -> list[TermOut]:
    """Return the glossary of a book as API models."""
    terms = app.glossary.terms(book.id)
    counts = (
        [0] * len(terms)
        if book.render_ir_key is None
        else term_block_counts(
            app.books.render_document(book), [term.source for term in terms], term_suffix(book)
        )
    )
    return [
        TermOut(
            id=term.id,
            source=term.source,
            target=term.target,
            kind=term.kind,
            origin=term.origin,
            block_count=count,
        )
        for term, count in zip(terms, counts, strict=True)
    ]


@router.get("/glossary")
def glossary(app: ServicesDep, book_id: str) -> list[TermOut]:
    """Return the glossary of a book with the number of blocks containing each term."""
    return glossary_out(app, app.book(book_id))


@router.post("/glossary/preview")
def preview_term(app: ServicesDep, book_id: str, request: TermIn) -> PreviewOut:
    """Return the blocks a glossary term affects."""
    book = app.book(book_id)
    manual = app.review.manual_blocks(book_id)
    found = affected_blocks(
        app.review.document(book_id), request.source.strip(), manual, term_suffix(book)
    )
    return PreviewOut(
        total=len(found),
        manual=sum(block.manual for block in found),
        blocks=[AffectedOut(**dataclasses.asdict(block)) for block in found],
    )


@router.post("/glossary")
async def save_term(app: ServicesDep, book_id: str, request: TermSave) -> TermOut:
    """Save a glossary term and optionally retranslate the blocks it affects.

    Manually edited blocks are not retranslated.
    """
    book = app.book(book_id)
    term = app.glossary.save(book_id, request.source, request.target)
    if book.render_ir_key is None:
        return term_out(term, None, term_suffix(book))
    rendered = app.books.render_document(book)
    found = affected_blocks(
        rendered, term.source, app.review.manual_blocks(book_id), term_suffix(book)
    )
    if request.retranslate:
        targets = [block.block_id for block in found if not block.manual]
        if targets:
            note = _TERM_NOTE.format(source=term.source, target=term.target)
            await app.jobs.start_revision(book, targets, note, propose=True)
    return term_out(term, rendered, term_suffix(book))


@router.delete("/glossary/{term_id}", status_code=204)
def delete_term(app: ServicesDep, book_id: str, term_id: int) -> None:
    """Delete a glossary term; existing translations are kept."""
    app.book(book_id)
    app.glossary.delete(book_id, term_id)


def _translation_text(translation: BlockTranslation) -> str:
    """Return the plain text of a translation, joining table cells with `` | ``."""
    if translation.cells is not None:
        return " | ".join(plain_text(cell) for row in translation.cells for cell in row)
    return plain_text(translation.text or "")


def _proposal_out(proposal: Proposal, current: BlockTranslation) -> ProposalOut:
    """Convert a proposal into its API model, comparing with the current translation."""
    return ProposalOut(
        id=proposal.id,
        block_id=proposal.block_id,
        page=proposal.page,
        source=plain_text(proposal.source),
        before=None
        if current.text is None and current.cells is None
        else _translation_text(current),
        after=_translation_text(proposal.translation),
        note=proposal.note,
        stale=proposal.stale,
    )


@router.get("/proposals")
def proposals(app: ServicesDep, book_id: str) -> list[ProposalOut]:
    """Return the proposed translations of a book in reading order."""
    app.book(book_id)
    document = app.review.document(book_id)
    current = {block.id: block.translation for block in document.blocks}
    return [
        _proposal_out(proposal, current[proposal.block_id])
        for proposal in app.proposals.pending(book_id)
    ]


@router.post("/proposals/accept")
def accept_proposals(app: ServicesDep, book_id: str, request: ProposalDecision) -> DecisionOut:
    """Write proposed translations into the book; proposals of changed blocks are kept."""
    app.book(book_id)
    decision = app.proposals.accept(book_id, request.ids, API_ORIGIN)
    return DecisionOut(applied=decision.applied, stale=decision.stale)


@router.post("/proposals/reject", status_code=204)
def reject_proposals(app: ServicesDep, book_id: str, request: ProposalDecision) -> None:
    """Discard proposed translations."""
    app.book(book_id)
    app.proposals.reject(book_id, request.ids)


def _read_qa(app: Services, render_id: str | None) -> QaOut | None:
    """Return the quality report of a render, or ``None`` before the first render."""
    if render_id is None:
        return None
    with app.infra.sessions() as session:
        record = session.get(Render, render_id)
    if record is None or record.qa_report is None:
        return None
    return QaOut.model_validate(record.qa_report)


@router.get("/export")
def export_info(app: ServicesDep, book_id: str) -> ExportInfo:
    """Return the Export PDF choices and the last quality report of a book."""
    book = app.book(book_id)
    choices = app.settings.render
    total = counts(app.books.render_document(book))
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
        qa=_read_qa(app, book.render_id),
        has_output=book.render_id is not None,
    )


@router.post("/export")
async def export(app: ServicesDep, book_id: str, request: ExportIn) -> QaOut:
    """Render the book with the chosen layout and return the quality report."""
    book = app.book(book_id)
    options = ExportOptions(
        profile=request.profile,
        paper=request.paper,
        body_font=request.body_font,
        font_size_pt=request.font_size_pt,
        margin=request.margin.strip() if request.margin else None,
    )
    app.exporter.settings(options)
    render_id = await app.jobs.render(book, options)
    report = _read_qa(app, render_id)
    if report is None:
        raise ConflictError(f"Render {render_id} finished without a quality report")
    return report
