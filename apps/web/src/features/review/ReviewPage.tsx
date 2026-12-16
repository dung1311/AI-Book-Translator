/** Review screen: source PDF and translation side by side with synced hover, editing and glossary. */

import {
  ArrowLeft,
  BookA,
  NotebookPen,
  ChevronLeft,
  ChevronRight,
  Copy,
  Flag,
  GitCompare,
  History,
  ListTree,
  Pencil,
  RefreshCw,
  Repeat,
  Search,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent } from "react";
import { api, urls, type Block, type BookDocument, type Proposal, type Term } from "../../api/client";
import { ConfirmDialog, Menu, errorText, useToast } from "../../components/ui";
import { formatNumber, genreLabel, langCode } from "../../lib/format";
import { escapeRegExp, plainText, type TermHighlight } from "../../lib/inline";
import { navigate } from "../../lib/router";
import { ExportDialog } from "../export/ExportDialog";
import { BlockView } from "./BlockView";
import { GlossaryPanel } from "./GlossaryPanel";
import { HistoryDialog } from "./HistoryDialog";
import { NavPanel } from "./NavPanel";
import { PdfPane } from "./PdfPane";
import { ProposalsPanel } from "./ProposalsPanel";

const HIDDEN_TYPES = new Set(["page_header", "page_footer", "list", "toc"]);
const HEADING_TYPES = new Set(["chapter", "heading", "section"]);
const HEADING_DEPTH: Record<string, number> = { chapter: 0, section: 1, heading: 2 };
const HEADING_INDENT = "\u00a0\u00a0\u00a0";
const EDITABLE_TYPES_EXCLUDED = new Set(["table", "figure", "equation"]);
const SCROLL_GUARD_MS = 600;
const BUSY_POLL_MS = 2000;
const FLASH_MS = 1600;
const HEADING_LABEL_CHARS = 60;
const SEARCH_LIMIT = 50;

function firstPage(block: Block): number {
  return block.boxes[0]?.page ?? 1;
}

function shownText(block: Block): string {
  return plainText(block.status === "translated" && block.translation ? block.translation : block.source);
}

function editable(block: Block): boolean {
  return block.status !== "skipped" && !EDITABLE_TYPES_EXCLUDED.has(block.type);
}

function termHighlight(terms: Term[]): TermHighlight | null {
  const targets = terms.filter((term) => term.target.trim());
  if (targets.length === 0) return null;
  const byTarget = new Map(targets.map((term) => [term.target.toLowerCase(), term]));
  const alternatives = [...byTarget.keys()]
    .sort((a, b) => b.length - a.length)
    .map(escapeRegExp)
    .join("|");
  return {
    pattern: new RegExp(`(?<![\\p{L}\\p{N}])(?:${alternatives})(?![\\p{L}\\p{N}])`, "giu"),
    title: (match) => {
      const term = byTarget.get(match.toLowerCase());
      return term ? `Thuật ngữ: ${term.source} → ${term.target}` : "";
    },
  };
}

/** Width of a block's first box in points. */
function boxWidth(block: Block): number {
  const [x0, , x1] = block.boxes[0].bbox;
  return Math.max(x1 - x0, 1);
}

export function ReviewPage({ bookId, blockId }: { bookId: string; blockId: string | null }) {
  const toast = useToast();
  const [doc, setDoc] = useState<BookDocument | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [terms, setTerms] = useState<Term[]>([]);
  const [page, setPage] = useState(1);
  const [hot, setHot] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [busyBlock, setBusyBlock] = useState<string | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; block: Block } | null>(null);
  const [historyFor, setHistoryFor] = useState<string | null>(null);
  const [glossary, setGlossary] = useState<{ seed: string | null } | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [showProposals, setShowProposals] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [showPdf, setShowPdf] = useState(false);
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState("");
  const [flagIndex, setFlagIndex] = useState(-1);
  const [flashBlock, setFlashBlock] = useState<string | null>(null);
  const [confirmRetranslate, setConfirmRetranslate] = useState<Block | null>(null);
  const [saved, setSaved] = useState(false);
  const [topBlock, setTopBlock] = useState<string | null>(null);
  const [reveal, setReveal] = useState<{ id: string; seq: number } | null>(null);
  const [showNav, setShowNav] = useState(true);
  const elements = useRef(new Map<string, HTMLDivElement>());
  const scrollRef = useRef<HTMLDivElement>(null);
  const guardUntil = useRef(0);
  const jumping = useRef(false);
  const jumped = useRef(false);

  const load = useCallback(async () => {
    try {
      const [document, glossaryTerms, pending] = await Promise.all([
        api.document(bookId),
        api.glossary(bookId),
        api.proposals(bookId),
      ]);
      setDoc(document);
      setTerms(glossaryTerms);
      setProposals(pending);
    } catch (error) {
      setLoadError(errorText(error));
    }
  }, [bookId]);

  useEffect(() => {
    void load();
  }, [load]);

  const bookBusy = doc !== null && (doc.book.status === "running" || doc.book.status === "queued");

  useEffect(() => {
    if (!bookBusy) return;
    const timer = window.setInterval(() => {
      api
        .book(bookId)
        .then((book) => {
          if (book.status !== "running" && book.status !== "queued") void load();
          else setDoc((current) => (current ? { ...current, book } : current));
        })
        .catch(() => undefined);
    }, BUSY_POLL_MS);
    return () => window.clearInterval(timer);
  }, [bookBusy, bookId, load]);

  const blocks = useMemo(() => (doc ? doc.blocks.filter((b) => !HIDDEN_TYPES.has(b.type)) : []), [doc]);
  const byId = useMemo(() => new Map(blocks.map((block) => [block.id, block])), [blocks]);
  const rows = useMemo(() => {
    const grouped: Block[][] = [];
    for (const block of blocks) {
      const last = grouped[grouped.length - 1];
      if (block.row_with_previous && last) last.push(block);
      else grouped.push([block]);
    }
    return grouped;
  }, [blocks]);
  const flagged = useMemo(
    () => blocks.filter((b) => b.status === "failed" || (b.status === "translated" && b.review.length > 0)),
    [blocks],
  );
  const headings = useMemo(() => blocks.filter((b) => HEADING_TYPES.has(b.type) && shownText(b).trim()), [blocks]);
  const structured = useMemo(() => headings.some((b) => b.type !== "heading"), [headings]);
  const highlight = useMemo(() => termHighlight(terms), [terms]);
  const translatable = doc ? doc.blocks.filter((b) => b.status !== "skipped").length : 0;
  const failedCount = useMemo(() => blocks.filter((b) => b.status === "failed").length, [blocks]);

  const retranslateFailed = async () => {
    try {
      const count = await api.retranslateFailed(bookId);
      toast(`Đang dịch lại ${formatNumber(count)} đoạn lỗi`);
      setDoc(await api.document(bookId));
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  const register = useCallback((id: string, element: HTMLDivElement | null) => {
    if (element) elements.current.set(id, element);
    else elements.current.delete(id);
  }, []);

  const jump = useCallback(
    (id: string) => {
      const block = byId.get(id);
      if (!block) return;
      jumping.current = true;
      setPage(firstPage(block));
      setHot(id);
      setReveal({ id, seq: Date.now() });
      elements.current.get(id)?.scrollIntoView({ block: "center", behavior: "smooth" });
    },
    [byId],
  );

  useEffect(() => {
    if (!doc || jumped.current) return;
    jumped.current = true;
    if (blockId && byId.has(blockId)) window.setTimeout(() => jump(blockId), 50);
  }, [doc, blockId, byId, jump]);

  const blockBelow = (ordered: { id: string; element: HTMLDivElement }[], y: number): string | null => {
    let low = 0;
    let high = ordered.length;
    while (low < high) {
      const mid = (low + high) >> 1;
      if (ordered[mid].element.getBoundingClientRect().bottom > y) high = mid;
      else low = mid + 1;
    }
    return low < ordered.length ? ordered[low].id : null;
  };

  const onScroll = () => {
    const container = scrollRef.current;
    if (!container) return;
    const ordered = blocks.flatMap((block) => {
      const element = elements.current.get(block.id);
      return element && element.offsetParent !== null ? [{ id: block.id, element }] : [];
    });
    const view = container.getBoundingClientRect();
    setTopBlock(blockBelow(ordered, view.top + 12));
    if (jumping.current || Date.now() <= guardUntil.current) return;
    const centered = blockBelow(ordered, view.top + view.height / 2);
    const block = centered ? byId.get(centered) : undefined;
    if (block && block.boxes.length > 0) setPage(firstPage(block));
  };

  const userScroll = () => {
    jumping.current = false;
  };

  const goToPage = (target: number) => {
    setPage(target);
    const block = blocks.find((b) => firstPage(b) >= target);
    if (block) {
      jumping.current = true;
      elements.current.get(block.id)?.scrollIntoView({ block: "start" });
    }
  };

  const hoverTranslation = (id: string | null) => {
    setHot(id);
    const block = id ? byId.get(id) : undefined;
    if (!block || block.boxes.length === 0) return;
    guardUntil.current = Date.now() + SCROLL_GUARD_MS;
    if (firstPage(block) !== page) setPage(firstPage(block));
    setReveal({ id: block.id, seq: Date.now() });
  };

  const hoverSource = (id: string | null) => {
    setHot(id);
    const element = id ? elements.current.get(id) : undefined;
    const container = scrollRef.current;
    if (!element || !container) return;
    const rect = element.getBoundingClientRect();
    const view = container.getBoundingClientRect();
    if (rect.bottom < view.top || rect.top > view.bottom) {
      guardUntil.current = Date.now() + SCROLL_GUARD_MS;
      element.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  };

  const replaceBlock = (id: string, patch: Partial<Block>) =>
    setDoc((current) =>
      current
        ? { ...current, blocks: current.blocks.map((b) => (b.id === id ? { ...b, ...patch } : b)) }
        : current,
    );

  const saveEdit = async (block: Block, text: string): Promise<boolean> => {
    try {
      const result = await api.editBlock(bookId, block.id, text);
      replaceBlock(block.id, { ...result });
      setSaved(true);
      return true;
    } catch (error) {
      toast(errorText(error), true);
      return false;
    }
  };

  const retranslate = async (block: Block) => {
    if (block.manual) {
      setConfirmRetranslate(block);
      return;
    }
    await runRetranslate(block);
  };

  const runRetranslate = async (block: Block) => {
    setBusyBlock(block.id);
    try {
      const result = await api.retranslateBlock(bookId, block.id);
      replaceBlock(block.id, { ...result });
      if (result.status === "failed") toast("Model vẫn chưa dịch được đoạn này");
      else if (block.manual) toast("Đã dịch lại đoạn · bản bạn sửa vẫn nằm trong Lịch sử");
      else toast("Đã dịch lại đoạn");
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setBusyBlock(null);
    }
  };

  const copy = (block: Block) => {
    void navigator.clipboard
      .writeText(shownText(block))
      .then(() => toast("Đã sao chép bản dịch"))
      .catch((error) => toast(errorText(error), true));
  };

  const openMenu = (event: MouseEvent, block: Block) => {
    if (event.shiftKey) return;
    event.preventDefault();
    setMenu({ x: event.clientX, y: event.clientY, block });
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT")) return;
      if (editing || menu || historyFor || exporting || confirmRetranslate || !hot) return;
      const block = byId.get(hot);
      if (!block) return;
      if (event.key === "Enter" && editable(block)) {
        event.preventDefault();
        setEditing(block.id);
      } else if (event.key.toLowerCase() === "r" && !event.ctrlKey && !event.metaKey && block.status !== "skipped") {
        event.preventDefault();
        void retranslate(block);
      } else if (event.key.toLowerCase() === "c" && (event.ctrlKey || event.metaKey)) {
        if (!window.getSelection()?.toString()) {
          event.preventDefault();
          copy(block);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const stepFlag = (delta: number) => {
    if (flagged.length === 0) return;
    const start = flagIndex < 0 && delta > 0 ? -1 : Math.min(flagIndex, flagged.length);
    const next = (start + delta + flagged.length) % flagged.length;
    setFlagIndex(next);
    jump(flagged[next].id);
    setFlashBlock(flagged[next].id);
  };

  useEffect(() => {
    if (!flashBlock) return;
    const timer = window.setTimeout(() => setFlashBlock(null), FLASH_MS);
    return () => window.clearTimeout(timer);
  }, [flashBlock]);

  const keepSource = async (block: Block) => {
    if (await saveEdit(block, block.source)) toast("Đã giữ bản gốc cho đoạn này");
  };

  const accept = async (block: Block) => {
    if (block.translation === null) return;
    if (await saveEdit(block, block.translation)) toast("Đã giữ nguyên bản dịch");
  };

  const currentHeading = useMemo(() => {
    if (!topBlock) return headings[0]?.id ?? "";
    let current = "";
    for (const block of blocks) {
      if (HEADING_TYPES.has(block.type) && headings.includes(block)) current = block.id;
      if (block.id === topBlock) break;
    }
    return current || (headings[0]?.id ?? "");
  }, [topBlock, blocks, headings]);

  const results = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (needle.length < 2) return [];
    return blocks
      .filter((b) => shownText(b).toLowerCase().includes(needle) || plainText(b.source).toLowerCase().includes(needle))
      .slice(0, SEARCH_LIMIT);
  }, [blocks, query]);

  if (loadError) {
    return (
      <main className="page">
        <div className="notice notice-danger">{loadError}</div>
        <a href="#/">← Về thư viện</a>
      </main>
    );
  }
  if (!doc) return <div className="loading">Đang tải bản dịch…</div>;

  const book = doc.book;
  const menuItems = menu
    ? [
        {
          label: "Sửa đoạn này",
          icon: <Pencil size={16} />,
          hint: "Enter",
          disabled: !editable(menu.block),
          onSelect: () => setEditing(menu.block.id),
        },
        {
          label: "Dịch lại đoạn này",
          icon: <RefreshCw size={16} />,
          hint: "R",
          disabled: menu.block.status === "skipped" || bookBusy,
          onSelect: () => void retranslate(menu.block),
        },
        {
          label: "Đổi cách dịch thuật ngữ…",
          icon: <Repeat size={16} />,
          onSelect: () => setGlossary({ seed: "" }),
        },
        { label: "", separator: true },
        {
          label: "Lịch sử chỉnh sửa",
          icon: <History size={16} />,
          onSelect: () => setHistoryFor(menu.block.id),
        },
        {
          label: "Sao chép bản dịch",
          icon: <Copy size={16} />,
          hint: "Ctrl C",
          onSelect: () => copy(menu.block),
        },
      ]
    : [];

  return (
    <div className="review">
      <header className="review-bar" style={{ position: "relative" }}>
        <button className="icon-btn" onClick={() => navigate({ name: "library" })} aria-label="Quay lại">
          <ArrowLeft size={20} />
        </button>
        <div className="review-title">
          <div className="t" title={book.title}>
            {book.title}
          </div>
          <div className="s">
            {langCode(book.source_lang)} → VI · {genreLabel(book.genre)} · {formatNumber(translatable)} đoạn
          </div>
        </div>
        <div className="review-center">
          {headings.length > 0 && (
            <select className="select chapter-select" value={currentHeading} onChange={(e) => jump(e.target.value)}>
              {headings.map((block) => {
                const label = shownText(block);
                const indent = structured ? HEADING_INDENT.repeat(HEADING_DEPTH[block.type] ?? 0) : "";
                return (
                  <option key={block.id} value={block.id}>
                    {indent}
                    {label.length > HEADING_LABEL_CHARS ? `${label.slice(0, HEADING_LABEL_CHARS)}…` : label}
                  </option>
                );
              })}
            </select>
          )}
          <button className="icon-btn" onClick={() => setSearching(!searching)} aria-label="Tìm kiếm">
            <Search size={19} />
          </button>
          {flagged.length > 0 ? (
            <div className="flag-nav">
              <Flag size={16} />
              <button className="flag-label" onClick={() => stepFlag(1)} title="Tới đoạn cần xem lại tiếp theo">
                Cần xem lại{" "}
                {flagIndex >= 0 && flagIndex < flagged.length
                  ? `${formatNumber(flagIndex + 1)}/${formatNumber(flagged.length)}`
                  : formatNumber(flagged.length)}
              </button>
              <button className="icon-btn" onClick={() => stepFlag(-1)} aria-label="Đoạn trước">
                <ChevronLeft size={17} />
              </button>
              <button className="icon-btn" onClick={() => stepFlag(1)} aria-label="Đoạn sau">
                <ChevronRight size={17} />
              </button>
            </div>
          ) : (
            <div className="flag-nav none">
              <Flag size={16} />
              <span style={{ marginLeft: 6 }}>Không còn đoạn cần xem lại</span>
            </div>
          )}
        </div>
        {failedCount > 0 && (
          <button
            className="btn btn-secondary"
            style={{ height: 42 }}
            disabled={bookBusy}
            title="Dịch lại mọi đoạn dịch lỗi bằng model của sách"
            onClick={() => void retranslateFailed()}
          >
            <RefreshCw size={17} /> Dịch lại {formatNumber(failedCount)} đoạn lỗi
          </button>
        )}
        {proposals.length > 0 && (
          <button
            className="btn btn-primary"
            style={{ height: 42 }}
            title="Bản dịch mới sau khi đổi thuật ngữ, chờ bạn nhận hoặc bỏ"
            onClick={() => {
              setGlossary(null);
              setShowProposals(!showProposals);
            }}
          >
            <GitCompare size={17} /> Đề xuất ({formatNumber(proposals.length)})
          </button>
        )}
        <button
          className="btn btn-secondary"
          style={{ height: 42 }}
          onClick={() => {
            setShowProposals(false);
            setGlossary(glossary ? null : { seed: null });
          }}
        >
          <BookA size={17} /> Thuật ngữ
        </button>
        <button
          className="btn btn-secondary"
          style={{ height: 42 }}
          title="Tóm tắt, thuật ngữ, xưng hô, văn phong"
          onClick={() => navigate({ name: "notes", bookId })}
        >
          <NotebookPen size={17} /> Ghi chú dịch
        </button>
        <button className="btn btn-primary" style={{ height: 42 }} disabled={bookBusy} onClick={() => setExporting(true)}>
          Xuất PDF
        </button>
        {searching && (
          <div className="search-pop">
            <div className="search">
              <Search size={16} />
              <input
                className="input"
                autoFocus
                placeholder="Tìm trong bản gốc và bản dịch…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Escape" && setSearching(false)}
              />
            </div>
            {query.trim().length >= 2 && (
              <div className="search-results">
                {results.length === 0 && <div className="muted small" style={{ padding: 8 }}>Không tìm thấy.</div>}
                {results.map((block) => (
                  <button
                    key={block.id}
                    className="search-hit"
                    onClick={() => {
                      setSearching(false);
                      jump(block.id);
                    }}
                  >
                    <div className="small muted">Trang {firstPage(block)}</div>
                    {shownText(block).slice(0, 140)}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </header>
      <div className="review-body">
        <PdfPane
          url={urls.sourcePdf(bookId)}
          pageCount={doc.page_count}
          page={page}
          onPage={goToPage}
          blocks={blocks}
          hot={hot}
          reveal={reveal}
          onHover={hoverSource}
          onPick={jump}
        />
        <section className="pane">
          <div className="pane-head">
            <span className="pane-label">Bản dịch · Tiếng Việt</span>
            <div className="pane-tools">
              {!showNav && !glossary && !showProposals && (
                <button className="btn btn-secondary btn-sm" onClick={() => setShowNav(true)}>
                  <ListTree size={15} /> Điều hướng
                </button>
              )}
              {saved && <span className="small">Đã lưu ·</span>}
              {bookBusy && <span className="small">Đang dịch lại ·</span>}
              <span style={{ color: "var(--text)" }}>Xem PDF tiếng Việt</span>
              <button
                className={`toggle ${showPdf ? "on" : ""}`}
                disabled={!book.has_output}
                title={book.has_output ? undefined : "Chưa có PDF tiếng Việt"}
                onClick={() => setShowPdf(!showPdf)}
                aria-label="Xem PDF tiếng Việt"
              />
            </div>
          </div>
          {showPdf ? (
            <iframe className="out-frame" title="PDF tiếng Việt" src={`${urls.output(bookId, "book.pdf")}?t=${book.updated_at}`} />
          ) : (
            <div
              className="trans-scroll"
              ref={scrollRef}
              onScroll={onScroll}
              onWheel={userScroll}
              onTouchStart={userScroll}
              onPointerDown={userScroll}
              onKeyDown={userScroll}
            >
              {rows.map((row) => {
                const views = row.map((block) => (
                  <BlockView
                    key={block.id}
                    block={block}
                    bookId={bookId}
                    hot={hot === block.id}
                    terms={highlight}
                    busy={busyBlock === block.id}
                    editing={editing === block.id}
                    onHover={hoverTranslation}
                    onContextMenu={openMenu}
                    onSave={(text) => saveEdit(block, text)}
                    onCancel={() => setEditing(null)}
                    flash={flashBlock === block.id}
                    onAccept={() => void accept(block)}
                    onEdit={() => setEditing(block.id)}
                    onRetranslate={() => void retranslate(block)}
                    onKeepSource={() => void keepSource(block)}
                    register={register}
                  />
                ));
                if (row.length === 1) return views[0];
                return (
                  <div className="figure-row-view" key={row[0].id}>
                    {row.map((block, index) => (
                      <div key={block.id} style={{ flex: `${boxWidth(block)} 1 0` }}>
                        {views[index]}
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>
          )}
        </section>
        {showNav && !showProposals && !glossary && (
          <NavPanel
            headings={headings}
            flagged={flagged}
            structured={structured}
            current={currentHeading}
            hot={hot}
            label={(block) => {
              const text = shownText(block);
              return text.length > HEADING_LABEL_CHARS ? `${text.slice(0, HEADING_LABEL_CHARS)}…` : text;
            }}
            page={firstPage}
            onJump={(id) => {
              jump(id);
              setFlashBlock(id);
            }}
            onClose={() => setShowNav(false)}
          />
        )}
        {showProposals && (
          <ProposalsPanel
            bookId={bookId}
            proposals={proposals}
            onChanged={load}
            onClose={() => setShowProposals(false)}
            onJump={jump}
          />
        )}
        {glossary && (
          <GlossaryPanel
            bookId={bookId}
            terms={terms}
            busy={bookBusy}
            initialSource={glossary.seed}
            onTermsChanged={() => {
              void api.glossary(bookId).then(setTerms);
              void api.book(bookId).then((b) => setDoc((current) => (current ? { ...current, book: b } : current)));
            }}
            onClose={() => setGlossary(null)}
            onJump={jump}
          />
        )}
      </div>
      {menu && <Menu x={menu.x} y={menu.y} items={menuItems} onClose={() => setMenu(null)} />}
      {historyFor && (
        <HistoryDialog
          bookId={bookId}
          blockId={historyFor}
          current={byId.get(historyFor)?.translation ?? null}
          onRestore={(text) => {
            const block = byId.get(historyFor);
            setHistoryFor(null);
            if (block) void saveEdit(block, text).then((ok) => ok && toast("Đã khôi phục bản dịch"));
          }}
          onClose={() => setHistoryFor(null)}
        />
      )}
      {confirmRetranslate && (
        <ConfirmDialog
          title="Dịch lại đoạn đã sửa tay?"
          message="Bản dịch mới của model sẽ thay bản bạn đã sửa. Bản sửa vẫn được giữ trong Lịch sử chỉnh sửa và khôi phục được bằng nút “Dùng bản này”."
          confirmLabel="Dịch lại"
          onConfirm={() => void runRetranslate(confirmRetranslate)}
          onClose={() => setConfirmRetranslate(null)}
        />
      )}
      {exporting && (
        <ExportDialog
          bookId={bookId}
          onClose={() => {
            setExporting(false);
            void api.book(bookId).then((b) => setDoc((current) => (current ? { ...current, book: b } : current)));
          }}
          onShowReview={() => stepFlag(1)}
        />
      )}
    </div>
  );
}
