/** Translation notes side panel: glossary terms with retranslation of affected blocks, forms of address and style. */

import { AlertTriangle, ArrowRight, Loader2, Plus, Search, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Notes, type Preview, type Term } from "../../api/client";
import { errorText, useToast } from "../../components/ui";
import { formatNumber } from "../../lib/format";
import { AddressList, StyleEditor } from "./NotesTabs";

const PREVIEW_LIMIT = 3;

type PanelTab = "terms" | "address" | "style";

const TABS: { key: PanelTab; label: string }[] = [
  { key: "terms", label: "Thuật ngữ" },
  { key: "address", label: "Xưng hô" },
  { key: "style", label: "Văn phong" },
];

interface Draft {
  source: string;
  oldTarget: string | null;
  target: string;
}

export function GlossaryPanel({
  bookId,
  terms,
  busy,
  initialSource,
  onTermsChanged,
  onClose,
  onJump,
}: {
  bookId: string;
  terms: Term[];
  busy: boolean;
  initialSource: string | null;
  onTermsChanged: () => void;
  onClose: () => void;
  onJump: (blockId: string) => void;
}) {
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<PanelTab>("terms");
  const [notes, setNotes] = useState<Notes | null>(null);

  const loadNotes = useCallback(async () => {
    try {
      setNotes(await api.notes(bookId));
    } catch (error) {
      toast(errorText(error), true);
    }
  }, [bookId, toast]);

  useEffect(() => {
    if (tab !== "terms" && notes === null) void loadNotes();
  }, [tab, notes, loadNotes]);

  const open = useCallback(
    (source: string) => {
      const existing = terms.find((term) => term.source.toLowerCase() === source.toLowerCase());
      setDraft({
        source: existing?.source ?? source,
        oldTarget: existing?.target ?? null,
        target: "",
      });
      setPreview(null);
    },
    [terms],
  );

  useEffect(() => {
    if (initialSource === null) return;
    setTab("terms");
    open(initialSource);
  }, [initialSource, open]);

  useEffect(() => {
    if (!draft?.source.trim()) {
      setPreview(null);
      return;
    }
    const timer = window.setTimeout(() => {
      setLoading(true);
      api
        .previewTerm(bookId, draft.source, draft.target)
        .then(setPreview)
        .catch((error) => toast(errorText(error), true))
        .finally(() => setLoading(false));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [bookId, draft?.source, draft?.target, toast]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return terms.filter(
      (term) =>
        !needle || term.source.toLowerCase().includes(needle) || term.target.toLowerCase().includes(needle),
    );
  }, [terms, query]);

  const save = async (retranslate: boolean) => {
    if (!draft) return;
    setSaving(true);
    try {
      await api.saveTerm(bookId, draft.source, draft.target, retranslate);
      toast(
        retranslate
          ? "Đã lưu thuật ngữ, đang dịch lại các đoạn liên quan; bản dịch mới sẽ chờ bạn duyệt ở nút Đề xuất"
          : "Đã lưu thuật ngữ",
      );
      setDraft(null);
      setPreview(null);
      onTermsChanged();
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (term: Term) => {
    try {
      await api.deleteTerm(bookId, term.id);
      onTermsChanged();
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  const toRetranslate = preview ? preview.total - preview.manual : 0;
  const valid = Boolean(draft?.source.trim() && draft?.target.trim());

  return (
    <aside className="side">
      <div className="side-head">
        <h2 style={{ fontSize: 17 }}>Ghi chú dịch</h2>
        <div className="spacer" />
        <button className="icon-btn" onClick={onClose} aria-label="Đóng">
          <X size={19} />
        </button>
      </div>
      <div className="side-tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            className={`side-tab ${tab === t.key ? "on" : ""}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab !== "terms" && (
        <div className="side-body">
          {notes === null && <div className="muted small">Đang tải…</div>}
          {notes && tab === "address" && (
            <AddressList bookId={bookId} entries={notes.address} onChange={loadNotes} />
          )}
          {notes && tab === "style" && <StyleEditor bookId={bookId} notes={notes} onSaved={setNotes} />}
        </div>
      )}
      <div className="side-body" hidden={tab !== "terms"}>
        {busy && (
          <div className="notice notice-success">
            <Loader2 className="spin" size={16} />
            <span className="grow">Đang dịch lại các đoạn theo thuật ngữ mới…</span>
          </div>
        )}
        {draft ? (
          <div className="term-editor">
            {draft.oldTarget === null ? (
              <label className="field" style={{ marginBottom: 10 }}>
                <span className="field-label">Thuật ngữ gốc</span>
                <input
                  className="input"
                  autoFocus
                  placeholder="Ví dụ: node"
                  value={draft.source}
                  onChange={(e) => setDraft({ ...draft, source: e.target.value })}
                />
              </label>
            ) : (
              <div style={{ display: "flex", alignItems: "baseline" }}>
                <strong style={{ fontSize: 17 }}>{draft.source}</strong>
                <span className="spacer" />
                {preview && <span className="muted small">{formatNumber(preview.total)} đoạn</span>}
              </div>
            )}
            <div className="pair">
              {draft.oldTarget !== null && <span className="old">{draft.oldTarget}</span>}
              {draft.oldTarget !== null && <ArrowRight size={16} color="var(--text-muted)" />}
              <input
                className="input"
                autoFocus={draft.oldTarget !== null}
                placeholder="Cách dịch thống nhất"
                value={draft.target}
                onChange={(e) => setDraft({ ...draft, target: e.target.value })}
                onKeyDown={(e) => e.key === "Escape" && setDraft(null)}
              />
            </div>
            {loading && <div className="muted small">Đang tìm các đoạn liên quan…</div>}
            {preview && !loading && (
              <>
                <div className="overline">
                  Xem trước · {formatNumber(toRetranslate)} đoạn sẽ được dịch lại
                </div>
                {preview.blocks.slice(0, PREVIEW_LIMIT).map((block) => (
                  <button
                    key={block.block_id}
                    className="affected"
                    style={{ display: "block", width: "100%", textAlign: "left", border: "none", cursor: "pointer" }}
                    onClick={() => onJump(block.block_id)}
                  >
                    <div className="where">
                      Trang {block.page}
                      {block.manual ? " · đã sửa tay" : ""}
                    </div>
                    {(block.translation ?? block.source).slice(0, 160)}
                    {(block.translation ?? block.source).length > 160 ? "…" : ""}
                  </button>
                ))}
                {preview.total > PREVIEW_LIMIT && (
                  <div className="small" style={{ color: "var(--primary)", fontWeight: 600, margin: "4px 0 10px" }}>
                    + {formatNumber(preview.total - PREVIEW_LIMIT)} đoạn khác
                  </div>
                )}
                {preview.total === 0 && <div className="muted small">Không có đoạn nào chứa thuật ngữ này.</div>}
                {preview.manual > 0 && (
                  <div className="notice notice-warning">
                    <AlertTriangle size={16} />
                    <span className="grow">
                      {preview.manual} đoạn bạn đã sửa tay sẽ không bị ghi đè.
                    </span>
                  </div>
                )}
              </>
            )}
            <div className="modal-foot" style={{ marginTop: 12, flexWrap: "wrap" }}>
              <button className="btn btn-ghost" onClick={() => setDraft(null)}>
                Hủy
              </button>
              <button className="btn btn-secondary" disabled={!valid || saving} onClick={() => void save(false)}>
                Chỉ lưu
              </button>
              <button
                className="btn btn-primary"
                disabled={!valid || saving || busy || toRetranslate === 0}
                onClick={() => void save(true)}
              >
                {saving && <Loader2 className="spin" size={16} />}
                Dịch lại {formatNumber(toRetranslate)} đoạn
              </button>
            </div>
          </div>
        ) : (
          <button className="btn btn-secondary" style={{ width: "100%", marginBottom: 14 }} onClick={() => open("")}>
            <Plus size={16} /> Thêm thuật ngữ
          </button>
        )}
        <div className="search" style={{ marginBottom: 6 }}>
          <Search size={16} />
          <input
            className="input"
            placeholder={`Tìm trong ${terms.length} thuật ngữ…`}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        {filtered.length === 0 && (
          <div className="muted small" style={{ padding: "18px 4px" }}>
            {terms.length === 0
              ? "Chưa có thuật ngữ. Thêm thuật ngữ để model dịch thống nhất trong cả cuốn."
              : "Không có thuật ngữ nào khớp."}
          </div>
        )}
        {filtered.map((term) => (
          <div key={term.id} className="term-row" onClick={() => open(term.source)}>
            <div>
              <div className="src">{term.source}</div>
              <div className="dst">{term.target}</div>
            </div>
            <span className="count">{formatNumber(term.block_count)}</span>
            <button
              className="icon-btn"
              title="Xóa thuật ngữ (giữ nguyên bản dịch hiện có)"
              onClick={(event) => {
                event.stopPropagation();
                void remove(term);
              }}
            >
              <Trash2 size={15} />
            </button>
          </div>
        ))}
      </div>
    </aside>
  );
}
