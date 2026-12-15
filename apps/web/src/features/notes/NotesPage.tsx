/** Translation notes screen: book summary, glossary, forms of address and style guide. */

import { ArrowLeft, ExternalLink, Loader2, Pencil, Play, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Address, type Notes, type Term } from "../../api/client";
import { ConfirmDialog, errorText, useToast } from "../../components/ui";
import {
  type AddressDraft,
  EMPTY_ADDRESS,
  addressBody,
  addressChapters,
  addressComplete,
  addressDraft,
} from "../../lib/format";
import { navigate } from "../../lib/router";

type NotesTab = "overview" | "terms" | "address" | "style";

const KIND_LABELS: Record<Term["kind"], string> = {
  person: "Nhân vật",
  place: "Địa danh",
  organization: "Tổ chức",
  term: "Thuật ngữ",
};

const GENDER_LABELS: Record<string, string> = { male: "nam", female: "nữ" };
const AGE_LABELS: Record<string, string> = {
  child: "trẻ em",
  young: "trẻ tuổi",
  adult: "trưởng thành",
  elderly: "lớn tuổi",
};

function OriginChip({ origin }: { origin: "manual" | "auto" }) {
  return origin === "auto" ? (
    <span className="chip chip-neutral">Tự sinh</span>
  ) : (
    <span className="chip chip-success">Bạn nhập</span>
  );
}

export function NotesPage({ bookId }: { bookId: string }) {
  const toast = useToast();
  const [notes, setNotes] = useState<Notes | null>(null);
  const [tab, setTab] = useState<NotesTab>("overview");
  const [summary, setSummary] = useState("");
  const [style, setStyle] = useState("");
  const [saving, setSaving] = useState(false);
  const [confirmPrepare, setConfirmPrepare] = useState(false);

  const load = useCallback(async () => {
    try {
      const loaded = await api.notes(bookId);
      setNotes(loaded);
      setSummary(loaded.summary);
      setStyle(loaded.style);
    } catch (error) {
      toast(errorText(error), true);
    }
  }, [bookId, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!notes) return <main className="page">Đang tải…</main>;
  const book = notes.book;
  const waiting = book.status === "paused" && book.step === "prepare";
  const preparing = book.status === "running" && book.step === "prepare";
  const active = book.status === "queued" || book.status === "running";
  const dirty = summary !== notes.summary || style !== notes.style;

  const saveProfile = async () => {
    setSaving(true);
    try {
      const saved = await api.saveNotes(bookId, summary, style);
      setNotes(saved);
      toast("Đã lưu. Các đoạn dịch sau sẽ dùng ghi chú mới");
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setSaving(false);
    }
  };

  const approve = async () => {
    try {
      if (dirty) await api.saveNotes(bookId, summary, style);
      await api.resume(bookId);
      toast("Đã duyệt, bắt đầu dịch");
      navigate({ name: "library" });
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  const prepareAgain = async () => {
    try {
      await api.prepareAgain(bookId);
      toast("Đang chuẩn bị lại; mục bạn nhập được giữ nguyên");
      void load();
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  const tabs: { key: NotesTab; label: string; count?: number }[] = [
    { key: "overview", label: "Tổng quan" },
    { key: "terms", label: "Thuật ngữ", count: notes.terms.length },
    { key: "address", label: "Xưng hô", count: notes.address.length },
    { key: "style", label: "Văn phong" },
  ];

  return (
    <main className="page">
      <button className="link-btn back-link" onClick={() => navigate({ name: "library" })}>
        <ArrowLeft size={15} /> Thư viện
      </button>
      <div className="page-head notes-head">
        <div>
          <h1 className="page-title">Ghi chú dịch</h1>
          <div className="page-sub" style={{ marginBottom: 0 }}>
            {book.title}
            {book.author ? ` · ${book.author}` : ""}
          </div>
        </div>
        <div className="spacer" />
        {book.has_translation && (
          <button
            className="btn btn-secondary"
            onClick={() => navigate({ name: "review", bookId, blockId: null })}
          >
            Mở màn duyệt
          </button>
        )}
        <button
          className="btn btn-secondary"
          disabled={active}
          onClick={() => setConfirmPrepare(true)}
        >
          <RefreshCw size={16} /> Chuẩn bị lại
        </button>
        {waiting && (
          <button className="btn btn-primary" onClick={() => void approve()}>
            <Play size={16} /> Duyệt và bắt đầu dịch
          </button>
        )}
      </div>
      {waiting && (
        <div className="notice notice-warning">
          Bước chuẩn bị đã xong. Xem lại thuật ngữ, xưng hô và văn phong, sửa nếu cần, rồi bấm
          “Duyệt và bắt đầu dịch”.
        </div>
      )}
      {preparing && (
        <div className="notice notice-info">
          <Loader2 className="spin" size={16} /> Đang chuẩn bị ({book.progress_done}/
          {book.progress_total || "…"} bước). Tải lại trang khi xong để xem kết quả.
        </div>
      )}
      {!notes.prepared && !preparing && !waiting && (
        <div className="notice notice-info">
          Sách chưa qua bước chuẩn bị. Bước này chạy tự động sau khi trích xuất; bạn vẫn có thể nhập
          trước thuật ngữ, xưng hô và văn phong.
        </div>
      )}
      <div className="tabs" role="tablist">
        {tabs.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            className={`tab ${tab === t.key ? "on" : ""}`}
            onClick={() => setTab(t.key)}
          >
            {t.label} {t.count !== undefined && <span>{t.count}</span>}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="notes-grid">
          <section className="card">
            <div className="card-head">
              <h2 className="card-title">Tóm tắt sách</h2>
            </div>
            <textarea
              className="notes-textarea"
              rows={6}
              value={summary}
              placeholder="Vài câu về nội dung, bối cảnh, nhân vật chính. Được gửi kèm mỗi lượt dịch."
              onChange={(event) => setSummary(event.target.value)}
            />
            <div className="notes-foot">
              <span className="field-hint">{notes.research_message}</span>
              <button
                className="btn btn-primary"
                disabled={!dirty || saving}
                onClick={() => void saveProfile()}
              >
                Lưu
              </button>
            </div>
          </section>
          <section className="card">
            <div className="card-head">
              <h2 className="card-title">Nhân vật</h2>
            </div>
            {notes.characters.length === 0 ? (
              <div className="muted">Không có danh sách nhân vật.</div>
            ) : (
              <ul className="plain-list">
                {notes.characters.map((character) => (
                  <li key={character.name}>
                    <strong>{character.name}</strong>
                    <span className="muted">
                      {" "}
                      · {GENDER_LABELS[character.gender] ?? "chưa rõ"}
                      {AGE_LABELS[character.age] ? ` · ${AGE_LABELS[character.age]}` : ""}
                      {character.role ? ` · ${character.role}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {notes.sources.length > 0 && (
              <>
                <h3 className="notes-subtitle">Nguồn tham khảo</h3>
                <ul className="plain-list">
                  {notes.sources.map((source) => (
                    <li key={source.url}>
                      <a href={source.url} target="_blank" rel="noreferrer noopener">
                        {source.title || source.url} <ExternalLink size={12} />
                      </a>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
        </div>
      )}

      {tab === "terms" && (
        <TermsTab bookId={bookId} terms={notes.terms} hasTranslation={book.has_translation} onChange={load} />
      )}
      {tab === "address" && (
        <AddressTab bookId={bookId} entries={notes.address} onChange={load} />
      )}
      {tab === "style" && (
        <section className="card">
          <div className="card-head">
            <h2 className="card-title">Văn phong</h2>
          </div>
          <textarea
            className="notes-textarea"
            rows={8}
            value={style}
            placeholder="- Người kể xưng “tôi”, giọng trang trọng…"
            onChange={(event) => setStyle(event.target.value)}
          />
          <div className="notes-foot">
            <span className="field-hint">Hướng dẫn văn phong được gửi kèm mỗi lượt dịch.</span>
            <button
              className="btn btn-primary"
              disabled={!dirty || saving}
              onClick={() => void saveProfile()}
            >
              Lưu
            </button>
          </div>
        </section>
      )}

      {confirmPrepare && (
        <ConfirmDialog
          title="Chuẩn bị lại?"
          message="Tạo lại tóm tắt, thuật ngữ, xưng hô và văn phong tự sinh (mục bạn nhập được giữ), rồi dịch lại toàn bộ sách theo ghi chú mới."
          confirmLabel="Chuẩn bị lại"
          onConfirm={() => void prepareAgain()}
          onClose={() => setConfirmPrepare(false)}
        />
      )}
    </main>
  );
}

function TermsTab({
  bookId,
  terms,
  hasTranslation,
  onChange,
}: {
  bookId: string;
  terms: Term[];
  hasTranslation: boolean;
  onChange: () => Promise<void>;
}) {
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("");
  const [target, setTarget] = useState("");
  const [edits, setEdits] = useState<Record<number, string>>({});

  const visible = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return needle
      ? terms.filter(
          (term) =>
            term.source.toLocaleLowerCase().includes(needle) ||
            term.target.toLocaleLowerCase().includes(needle),
        )
      : terms;
  }, [terms, query]);

  const save = async (termSource: string, termTarget: string) => {
    try {
      await api.saveTerm(bookId, termSource, termTarget, false);
      toast("Đã lưu thuật ngữ");
      await onChange();
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  const remove = async (term: Term) => {
    try {
      await api.deleteTerm(bookId, term.id);
      await onChange();
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  return (
    <section className="card">
      <div className="notes-toolbar">
        <input
          className="input"
          placeholder="Tìm thuật ngữ…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <input
          className="input"
          placeholder="Thuật ngữ gốc"
          value={source}
          onChange={(event) => setSource(event.target.value)}
        />
        <input
          className="input"
          placeholder="Bản dịch"
          value={target}
          onChange={(event) => setTarget(event.target.value)}
        />
        <button
          className="btn btn-primary"
          disabled={!source.trim() || !target.trim()}
          onClick={() =>
            void save(source, target).then(() => {
              setSource("");
              setTarget("");
            })
          }
        >
          <Plus size={16} /> Thêm
        </button>
      </div>
      {hasTranslation && (
        <div className="field-hint" style={{ marginBottom: 12 }}>
          Sửa ở đây áp dụng cho các đoạn dịch sau. Để dịch lại ngay các đoạn đã dịch, đổi thuật ngữ
          trong màn duyệt (bảng Thuật ngữ).
        </div>
      )}
      {visible.length === 0 ? (
        <div className="empty">Chưa có thuật ngữ.</div>
      ) : (
        <table className="notes-table">
          <thead>
            <tr>
              <th>Gốc</th>
              <th>Bản dịch</th>
              <th>Loại</th>
              <th>Nguồn</th>
              {hasTranslation && <th className="num">Số đoạn</th>}
              <th />
            </tr>
          </thead>
          <tbody>
            {visible.map((term) => {
              const value = edits[term.id] ?? term.target;
              const changed = value.trim() !== term.target && value.trim() !== "";
              return (
                <tr key={term.id}>
                  <td>{term.source}</td>
                  <td>
                    <input
                      className="input input-compact"
                      value={value}
                      onChange={(event) => setEdits({ ...edits, [term.id]: event.target.value })}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" && changed) void save(term.source, value);
                      }}
                    />
                  </td>
                  <td className="muted">{KIND_LABELS[term.kind]}</td>
                  <td>
                    <OriginChip origin={term.origin} />
                  </td>
                  {hasTranslation && <td className="num">{term.block_count}</td>}
                  <td className="row-actions">
                    {changed && (
                      <button className="btn btn-secondary btn-small" onClick={() => void save(term.source, value)}>
                        Lưu
                      </button>
                    )}
                    <button className="icon-btn" title="Xóa" onClick={() => void remove(term)}>
                      <Trash2 size={16} />
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}


function AddressTab({
  bookId,
  entries,
  onChange,
}: {
  bookId: string;
  entries: Address[];
  onChange: () => Promise<void>;
}) {
  const toast = useToast();
  const [draft, setDraft] = useState(EMPTY_ADDRESS);
  const complete = addressComplete(draft);

  const save = async (entry: AddressDraft) => {
    try {
      await api.saveAddress(bookId, addressBody(entry));
      toast("Đã lưu xưng hô");
      await onChange();
      return true;
    } catch (error) {
      toast(errorText(error), true);
      return false;
    }
  };

  const remove = async (entry: Address) => {
    try {
      await api.deleteAddress(bookId, entry.id);
      await onChange();
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  return (
    <section className="card">
      <div className="notes-toolbar address-toolbar">
        <input
          className="input"
          placeholder="Người nói"
          value={draft.speaker}
          onChange={(event) => setDraft({ ...draft, speaker: event.target.value })}
        />
        <input
          className="input"
          placeholder="Người nghe"
          value={draft.listener}
          onChange={(event) => setDraft({ ...draft, listener: event.target.value })}
        />
        <input
          className="input"
          placeholder="Tự xưng (tôi, em…)"
          value={draft.self_term}
          onChange={(event) => setDraft({ ...draft, self_term: event.target.value })}
        />
        <input
          className="input"
          placeholder="Gọi người nghe (anh, ngài…)"
          value={draft.other_term}
          onChange={(event) => setDraft({ ...draft, other_term: event.target.value })}
        />
        <input
          className="input"
          placeholder="Từ chương (trống: cả sách)"
          inputMode="numeric"
          value={draft.from_chapter}
          onChange={(event) => setDraft({ ...draft, from_chapter: event.target.value })}
        />
        <button
          className="btn btn-primary"
          disabled={!complete}
          onClick={() =>
            void save(draft).then((ok) => {
              if (ok) setDraft(EMPTY_ADDRESS);
            })
          }
        >
          <Plus size={16} /> Thêm
        </button>
      </div>
      {entries.length === 0 ? (
        <div className="empty">
          Chưa có cặp xưng hô. Sách văn học được tự sinh xưng hô ở bước chuẩn bị.
        </div>
      ) : (
        <table className="notes-table">
          <thead>
            <tr>
              <th>Người nói</th>
              <th>Người nghe</th>
              <th>Tự xưng</th>
              <th>Gọi người nghe</th>
              <th>Áp dụng</th>
              <th>Nguồn</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.id}>
                <td>{entry.speaker}</td>
                <td>{entry.listener}</td>
                <td>{entry.self_term}</td>
                <td>{entry.other_term}</td>
                <td>{addressChapters(entry.from_chapter)}</td>
                <td>
                  <OriginChip origin={entry.origin} />
                </td>
                <td className="row-actions">
                  <button
                    className="icon-btn"
                    title="Sửa"
                    onClick={() => setDraft(addressDraft(entry))}
                  >
                    <Pencil size={15} />
                  </button>
                  <button className="icon-btn" title="Xóa" onClick={() => void remove(entry)}>
                    <Trash2 size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
