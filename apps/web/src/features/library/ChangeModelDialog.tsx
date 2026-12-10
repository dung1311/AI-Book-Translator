/** Dialog changing the model of a book; a running job restarts with the new model. */

import { useEffect, useState } from "react";
import { api, type Book, type Options } from "../../api/client";
import { Modal, errorText, useToast } from "../../components/ui";

export function ChangeModelDialog({ book, onClose }: { book: Book; onClose: () => void }) {
  const toast = useToast();
  const [options, setOptions] = useState<Options | null>(null);
  const [choice, setChoice] = useState(`${book.profile}::${book.model}`);

  useEffect(() => {
    api
      .options()
      .then(setOptions)
      .catch((error) => toast(errorText(error), true));
  }, [toast]);

  const keys = new Set(options?.models.map((m) => `${m.profile}::${m.model}`));

  const save = async () => {
    const [profile, ...rest] = choice.split("::");
    try {
      await api.changeModel(book.id, profile as "local" | "cloud", rest.join("::"));
      toast("Đã đổi model");
      onClose();
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  return (
    <Modal title="Đổi model" onClose={onClose} width={480}>
      <p className="muted" style={{ marginTop: 0 }}>
        Đang dùng: {book.profile_label} · {book.model}. Nếu sách đang dịch, các đoạn còn lại sẽ dịch
        bằng model mới; đoạn đã dịch được giữ nguyên.
      </p>
      <label className="field">
        <span className="field-label">Model</span>
        <select className="select" value={choice} onChange={(e) => setChoice(e.target.value)}>
          {!keys.has(`${book.profile}::${book.model}`) && (
            <option value={`${book.profile}::${book.model}`}>
              {book.profile_label} · {book.model}
            </option>
          )}
          {options?.models.map((m) => (
            <option key={`${m.profile}::${m.model}`} value={`${m.profile}::${m.model}`}>
              {m.label} · {m.model}
            </option>
          ))}
        </select>
        <span className="field-hint">Danh sách model lấy từ trang Cài đặt.</span>
      </label>
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>
          Hủy
        </button>
        <button className="btn btn-primary" onClick={() => void save()}>
          Đổi model
        </button>
      </div>
    </Modal>
  );
}
