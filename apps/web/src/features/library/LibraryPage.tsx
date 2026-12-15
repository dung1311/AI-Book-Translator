/** Library screen: book table with realtime progress, filters, search and row actions. */

import {
  ArrowRight,
  Download,
  MoreHorizontal,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Cpu,
  Ban,
  FileText,
  NotebookPen,
  ScanText,
} from "lucide-react";
import { useEffect, useMemo, useState, type MouseEvent } from "react";
import { api, urls, type Book } from "../../api/client";
import { ConfirmDialog, Menu, errorText, useToast, type MenuItem } from "../../components/ui";
import {
  STEP_LABELS,
  formatDuration,
  formatNumber,
  genreLabel,
  inTab,
  langCode,
  needsReview,
  relativeTime,
  type LibraryTab,
} from "../../lib/format";
import { navigate } from "../../lib/router";
import { AddBookDialog } from "../add-book/AddBookDialog";
import { ChangeModelDialog } from "./ChangeModelDialog";

const TABS: { key: LibraryTab; label: string }[] = [
  { key: "all", label: "Tất cả" },
  { key: "processing", label: "Đang xử lý" },
  { key: "review", label: "Cần xem lại" },
  { key: "done", label: "Hoàn thành" },
];

/** Subscribe to the library stream; returns the books and whether the stream is open. */
function useLibrary(): Book[] | null {
  const [books, setBooks] = useState<Book[] | null>(null);
  useEffect(() => {
    const source = new EventSource(urls.events);
    source.addEventListener("books", (event) => {
      setBooks(JSON.parse((event as MessageEvent<string>).data) as Book[]);
    });
    return () => source.close();
  }, []);
  return books;
}

function useNow(intervalMs: number): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

function percent(book: Book): number | null {
  if (book.progress_total <= 0) return null;
  return Math.min(100, Math.round((book.progress_done / book.progress_total) * 100));
}

function StatusCell({ book }: { book: Book }) {
  if (book.status === "running" && book.step) {
    const pct = percent(book);
    const indeterminate = book.step === "render" || pct === null;
    let sub = "";
    if (book.step === "extract")
      sub =
        book.progress_total > 0
          ? `${formatNumber(book.progress_done)} / ${formatNumber(book.progress_total)} trang`
          : `${formatNumber(book.page_count)} trang · bước tiếp theo: chuẩn bị`;
    else if (book.step === "prepare")
      sub =
        book.progress_total > 0
          ? `Tóm tắt, thuật ngữ, xưng hô, văn phong · ${formatNumber(book.progress_done)} / ${formatNumber(book.progress_total)} bước`
          : "Tóm tắt, thuật ngữ, xưng hô, văn phong";
    else if (book.step === "render") sub = "Dàn trang và xuất PDF tiếng Việt";
    else if (book.progress_total > 0) {
      sub = `${formatNumber(book.progress_done)} / ${formatNumber(book.progress_total)} đoạn`;
      if (book.eta_s !== null) sub += ` · còn khoảng ${formatDuration(book.eta_s)}`;
    }
    const chapter = book.step === "translate" ? book.message : "";

    return (
      <div>
        <div className="status-line">
          <span>{STEP_LABELS[book.step]}</span>
          {!indeterminate && <span className="pct">{pct}%</span>}
        </div>
        <div className={`progress ${indeterminate ? "indeterminate" : ""}`}>
          <div style={indeterminate ? undefined : { width: `${pct}%` }} />
        </div>
        <div className="status-sub">{sub}</div>
        {chapter && (
          <div className="status-sub" title={chapter}>
            {chapter.length > 70 ? `${chapter.slice(0, 70)}…` : chapter}
          </div>
        )}
      </div>
    );
  }
  if (book.status === "queued") return <span className="chip chip-neutral">Đang chờ</span>;
  if (book.status === "paused" && book.step === "prepare") {
    return (
      <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
        <span className="chip chip-warning">Chờ duyệt ghi chú dịch</span>
        <button
          className="link-btn"
          onClick={(event) => {
            event.stopPropagation();
            navigate({ name: "notes", bookId: book.id });
          }}
        >
          Xem và duyệt <ArrowRight size={15} />
        </button>
      </div>
    );
  }
  if (book.status === "paused" || book.status === "cancelled") {
    const pct = percent(book);
    return (
      <div>
        <div className="status-line">
          <span>{book.status === "paused" ? "Đã tạm dừng" : "Đã hủy"}</span>
          {pct !== null && <span className="pct">{pct}%</span>}
        </div>
        {pct !== null && (
          <div className="progress">
            <div style={{ width: `${pct}%`, background: "var(--text-soft)" }} />
          </div>
        )}
        <div className="status-sub">Nhấn tiếp tục để dịch tiếp, đoạn đã dịch được giữ lại</div>
      </div>
    );
  }
  if (book.status === "failed") {
    return (
      <div>
        <span className="chip chip-danger">Lỗi</span>
        <div className="status-sub" title={book.message} style={{ marginTop: 6 }}>
          {book.message.length > 110 ? `${book.message.slice(0, 110)}…` : book.message}
        </div>
      </div>
    );
  }
  if (needsReview(book)) {
    const count = book.review_count + book.failed_count;
    return (
      <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
        <span className="chip chip-warning">{count} đoạn cần xem lại</span>
        <button
          className="link-btn"
          onClick={(event) => {
            event.stopPropagation();
            navigate({ name: "review", bookId: book.id, blockId: null });
          }}
        >
          Duyệt bản dịch <ArrowRight size={15} />
        </button>
      </div>
    );
  }
  return <span className="chip chip-success">Hoàn thành</span>;
}

export function LibraryPage() {
  const books = useLibrary();
  const now = useNow(30000);
  const toast = useToast();
  const [tab, setTab] = useState<LibraryTab>("all");
  const [query, setQuery] = useState("");
  const [adding, setAdding] = useState(false);
  const [menu, setMenu] = useState<{ x: number; y: number; book: Book } | null>(null);
  const [deleting, setDeleting] = useState<Book | null>(null);
  const [reextracting, setReextracting] = useState<Book | null>(null);
  const [changing, setChanging] = useState<Book | null>(null);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (books ?? []).filter(
      (book) =>
        inTab(book, tab) &&
        (!needle ||
          book.title.toLowerCase().includes(needle) ||
          book.author.toLowerCase().includes(needle)),
    );
  }, [books, tab, query]);

  const run = async (action: () => Promise<unknown>, done?: string) => {
    try {
      await action();
      if (done) toast(done);
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  const openMenu = (event: MouseEvent, book: Book) => {
    event.stopPropagation();
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect();
    setMenu({ x: rect.right - 230, y: rect.bottom + 4, book });
  };

  const menuItems = (book: Book): MenuItem[] => {
    const active = book.status === "queued" || book.status === "running";
    return [
      {
        label: "Mở màn duyệt bản dịch",
        icon: <FileText size={16} />,
        disabled: !book.has_translation,
        onSelect: () => navigate({ name: "review", bookId: book.id, blockId: null }),
      },
      {
        label: "Ghi chú dịch (thuật ngữ, xưng hô, văn phong)",
        icon: <NotebookPen size={16} />,
        onSelect: () => navigate({ name: "notes", bookId: book.id }),
      },
      {
        label: "Đổi model…",
        icon: <Cpu size={16} />,
        onSelect: () => setChanging(book),
      },
      {
        label: book.status === "done" ? "Chạy lại (giữ đoạn đã dịch)" : "Thử lại",
        icon: <RefreshCw size={16} />,
        disabled: active,
        onSelect: () => run(() => api.resume(book.id), "Đã đưa vào hàng đợi"),
      },
      {
        label: "Trích xuất lại từ PDF…",
        icon: <ScanText size={16} />,
        disabled: active || book.status === "paused",
        onSelect: () => setReextracting(book),
      },
      {
        label: "Hủy dịch",
        icon: <Ban size={16} />,
        disabled: !active,
        onSelect: () => run(() => api.cancel(book.id)),
      },
      {
        label: "Tải trang đối chiếu (HTML)",
        icon: <Download size={16} />,
        disabled: !book.has_output,
        onSelect: () => window.open(urls.output(book.id, "review.html"), "_blank"),
      },
      { label: "", separator: true },
      {
        label: "Xóa sách",
        icon: <Trash2 size={16} />,
        danger: true,
        onSelect: () => setDeleting(book),
      },
    ];
  };

  const counts = Object.fromEntries(
    TABS.map((t) => [t.key, (books ?? []).filter((book) => inTab(book, t.key)).length]),
  ) as Record<LibraryTab, number>;

  return (
    <main className="page">
      <div className="page-head">
        <h1 className="page-title">Thư viện</h1>
        <div className="spacer" />
        <div className="search" style={{ width: 310 }}>
          <Search size={17} />
          <input
            className="input"
            placeholder="Tìm sách, tác giả…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <button className="btn btn-primary" style={{ height: 44 }} onClick={() => setAdding(true)}>
          <Plus size={18} /> Thêm sách
        </button>
      </div>
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            className={`tab ${tab === t.key ? "on" : ""}`}
            onClick={() => setTab(t.key)}
          >
            {t.label} <span>{counts[t.key]}</span>
          </button>
        ))}
      </div>
      <div className="table">
        <div className="table-head">
          <span>Sách</span>
          <span>Trạng thái</span>
          <span>Cập nhật</span>
          <span />
        </div>
        {books === null && <div className="empty">Đang tải…</div>}
        {books !== null && visible.length === 0 && (
          <div className="empty">
            {books.length === 0 ? (
              <>
                Thư viện còn trống.{" "}
                <button className="link-btn" onClick={() => setAdding(true)}>
                  Thêm cuốn sách đầu tiên
                </button>
              </>
            ) : (
              "Không có sách nào khớp."
            )}
          </div>
        )}
        {visible.map((book) => {
          const active = book.status === "queued" || book.status === "running";
          const resumable = book.status === "paused" || book.status === "cancelled" || book.status === "failed";
          return (
            <div
              key={book.id}
              className="book-row"
              onClick={() =>
                book.has_translation
                  ? navigate({ name: "review", bookId: book.id, blockId: null })
                  : toast("Sách chưa có bản dịch để duyệt")
              }
            >
              <div className="book-cell">
                <img className="cover" src={urls.thumbnail(book.id)} alt="" loading="lazy" />
                <div style={{ minWidth: 0 }}>
                  <div className="book-title" title={book.title}>
                    {book.title}
                  </div>
                  <div className="book-meta">
                    {[
                      book.author,
                      `${formatNumber(book.page_count)} trang`,
                      genreLabel(book.genre),
                      langCode(book.source_lang),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                </div>
              </div>
              <StatusCell book={book} />
              <div className="muted">{relativeTime(book.updated_at, now)}</div>
              <div className="row-actions">
                {active && (
                  <button
                    className="icon-btn"
                    title="Tạm dừng"
                    onClick={(event) => {
                      event.stopPropagation();
                      void run(() => api.pause(book.id));
                    }}
                  >
                    <Pause size={18} />
                  </button>
                )}
                {resumable && (
                  <button
                    className="icon-btn"
                    title="Tiếp tục"
                    onClick={(event) => {
                      event.stopPropagation();
                      void run(() => api.resume(book.id));
                    }}
                  >
                    <Play size={18} />
                  </button>
                )}
                {book.status === "done" && (
                  <a
                    className="icon-btn"
                    title="Tải PDF tiếng Việt"
                    href={urls.output(book.id, "book.pdf", true)}
                    onClick={(event) => event.stopPropagation()}
                  >
                    <Download size={18} />
                  </a>
                )}
                <button className="icon-btn" title="Thêm" onClick={(event) => openMenu(event, book)}>
                  <MoreHorizontal size={18} />
                </button>
              </div>
            </div>
          );
        })}
      </div>
      {menu && (
        <Menu x={menu.x} y={menu.y} items={menuItems(menu.book)} onClose={() => setMenu(null)} />
      )}
      {adding && <AddBookDialog onClose={() => setAdding(false)} />}
      {changing && <ChangeModelDialog book={changing} onClose={() => setChanging(null)} />}
      {reextracting && (
        <ConfirmDialog
          title="Trích xuất lại từ PDF?"
          message={
            <>
              Đọc lại <strong>{reextracting.title}</strong> bằng bộ trích xuất mới nhất (chương, thứ tự đọc, OCR…) rồi
              dịch tiếp. Đoạn có nội dung không đổi giữ nguyên bản dịch và bản sửa tay. Đoạn bị tách hoặc gộp khác trước
              sẽ được dịch lại; bản sửa tay của chúng không còn hiện trong màn duyệt.
            </>
          }
          confirmLabel="Trích xuất lại"
          onConfirm={() => run(() => api.extractAgain(reextracting.id), "Đã đưa vào hàng đợi")}
          onClose={() => setReextracting(null)}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Xóa sách?"
          message={
            <>
              Xóa <strong>{deleting.title}</strong> cùng bản dịch, lịch sử chỉnh sửa và thuật ngữ.
              Không thể hoàn tác.
            </>
          }
          confirmLabel="Xóa sách"
          danger
          onConfirm={() => run(() => api.deleteBook(deleting.id), "Đã xóa sách")}
          onClose={() => setDeleting(null)}
        />
      )}
    </main>
  );
}
