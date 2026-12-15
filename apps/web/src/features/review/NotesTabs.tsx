/** Compact forms-of-address and style editors for the review side panel. */

import { ArrowRight, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { api, type Address, type Notes } from "../../api/client";
import { errorText, useToast } from "../../components/ui";

type AddressDraft = Omit<Address, "id" | "origin">;

const EMPTY_ADDRESS: AddressDraft = {
  speaker: "",
  listener: "",
  self_term: "",
  other_term: "",
};

const APPLY_HINT =
  "Áp dụng cho các đoạn dịch sau. Dùng “Dịch lại đoạn này” để áp dụng cho đoạn đã dịch.";

/** List, add, change and delete the forms of address of a book. */
export function AddressList({
  bookId,
  entries,
  onChange,
}: {
  bookId: string;
  entries: Address[];
  onChange: () => Promise<void>;
}) {
  const toast = useToast();
  const [draft, setDraft] = useState<AddressDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const complete =
    draft !== null && Object.values(draft).every((value) => value.trim());

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    try {
      await api.saveAddress(bookId, draft);
      toast("Đã lưu xưng hô");
      setDraft(null);
      await onChange();
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setSaving(false);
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

  const field = (key: keyof AddressDraft, placeholder: string) => (
    <input
      className="input"
      placeholder={placeholder}
      value={draft?.[key] ?? ""}
      onChange={(event) =>
        draft && setDraft({ ...draft, [key]: event.target.value })
      }
      onKeyDown={(event) => event.key === "Escape" && setDraft(null)}
    />
  );

  return (
    <>
      {draft ? (
        <div className="term-editor address-editor">
          {field("speaker", "Người nói")}
          {field("listener", "Người nghe")}
          {field("self_term", "Tự xưng (tôi, em…)")}
          {field("other_term", "Gọi người nghe (anh, ngài…)")}
          <div className="field-hint">{APPLY_HINT}</div>
          <div className="modal-foot" style={{ marginTop: 10 }}>
            <button className="btn btn-ghost" onClick={() => setDraft(null)}>
              Hủy
            </button>
            <button
              className="btn btn-primary"
              disabled={!complete || saving}
              onClick={() => void save()}
            >
              {saving && <Loader2 className="spin" size={16} />}
              Lưu
            </button>
          </div>
        </div>
      ) : (
        <button
          className="btn btn-secondary"
          style={{ width: "100%", marginBottom: 14 }}
          onClick={() => setDraft(EMPTY_ADDRESS)}
        >
          <Plus size={16} /> Thêm cặp xưng hô
        </button>
      )}
      {entries.length === 0 && (
        <div className="muted small" style={{ padding: "18px 4px" }}>
          Chưa có cặp xưng hô. Sách văn học được tự sinh xưng hô ở bước chuẩn
          bị.
        </div>
      )}
      {entries.map((entry) => (
        <div key={entry.id} className="term-row">
          <div>
            <div className="src">
              {entry.speaker} <ArrowRight size={12} /> {entry.listener}
            </div>
            <div className="dst">
              xưng “{entry.self_term}”, gọi “{entry.other_term}”
              {entry.origin === "auto" && (
                <span className="muted"> · tự sinh</span>
              )}
            </div>
          </div>
          <span className="row-actions" style={{ marginLeft: "auto" }}>
            <button
              className="icon-btn"
              title="Sửa"
              onClick={() =>
                setDraft({
                  speaker: entry.speaker,
                  listener: entry.listener,
                  self_term: entry.self_term,
                  other_term: entry.other_term,
                })
              }
            >
              <Pencil size={15} />
            </button>
            <button
              className="icon-btn"
              title="Xóa"
              onClick={() => void remove(entry)}
            >
              <Trash2 size={15} />
            </button>
          </span>
        </div>
      ))}
    </>
  );
}

/** Edit the style guide of a book. */
export function StyleEditor({
  bookId,
  notes,
  onSaved,
}: {
  bookId: string;
  notes: Notes;
  onSaved: (notes: Notes) => void;
}) {
  const toast = useToast();
  const [style, setStyle] = useState(notes.style);
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      onSaved(await api.saveNotes(bookId, notes.summary, style));
      toast("Đã lưu văn phong");
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <textarea
        className="notes-textarea"
        rows={14}
        value={style}
        placeholder="- Người kể xưng “tôi”, giọng trang trọng…"
        onChange={(event) => setStyle(event.target.value)}
      />
      <div className="field-hint" style={{ margin: "8px 0" }}>
        Hướng dẫn văn phong được gửi kèm mỗi lượt dịch. {APPLY_HINT}
      </div>
      <button
        className="btn btn-primary"
        style={{ width: "100%" }}
        disabled={style === notes.style || saving}
        onClick={() => void save()}
      >
        {saving && <Loader2 className="spin" size={16} />}
        Lưu văn phong
      </button>
    </>
  );
}
