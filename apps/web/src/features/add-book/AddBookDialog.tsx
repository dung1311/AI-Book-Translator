/** Add book dialog: choose a PDF, review detected facts, pick language, genre and model. */

import { Check, FileText, Loader2, Upload as UploadIcon } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { api, type Genre, type Options, type Upload } from "../../api/client";
import { Modal, Segmented, errorText, useToast } from "../../components/ui";
import { formatBytes, formatNumber } from "../../lib/format";

function modelKey(profile: string, model: string): string {
  return `${profile}::${model}`;
}

export function AddBookDialog({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [options, setOptions] = useState<Options | null>(null);
  const [upload, setUpload] = useState<Upload | null>(null);
  const [uploading, setUploading] = useState(false);
  const [drag, setDrag] = useState(false);
  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [lang, setLang] = useState("");
  const [genre, setGenre] = useState<Genre>("technical");
  const [model, setModel] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [webResearch, setWebResearch] = useState(true);
  const [reviewGlossary, setReviewGlossary] = useState(false);

  useEffect(() => {
    api
      .options()
      .then((value) => {
        setOptions(value);
        setLang(value.default_language);
        const preferred =
          value.models.find((choice) => choice.profile === value.default_profile) ?? value.models[0];
        if (preferred) setModel(modelKey(preferred.profile, preferred.model));
      })
      .catch((error) => toast(errorText(error), true));
  }, [toast]);

  const choose = async (file: File | undefined) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      toast("Chỉ nhận file PDF", true);
      return;
    }
    setUploading(true);
    try {
      const info = await api.upload(file);
      setUpload(info);
      setTitle(info.title || file.name.replace(/\.pdf$/i, ""));
      setAuthor(info.author);
      if (info.detected_lang) setLang(info.detected_lang);
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setDrag(false);
    void choose(event.dataTransfer.files[0]);
  };

  const submit = async () => {
    if (!upload || !options) return;
    const [profile, ...rest] = model.split("::");
    setSubmitting(true);
    try {
      await api.createBook({
        upload_id: upload.upload_id,
        title,
        author,
        genre,
        source_lang: lang,
        profile: profile as "local" | "cloud",
        model: rest.join("::"),
        web_research: webResearch,
        review_glossary: reviewGlossary,
      });
      toast("Đã thêm sách, bắt đầu dịch");
      onClose();
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setSubmitting(false);
    }
  };

  const detected = upload?.detected_lang && upload.detected_lang === lang;
  const mismatch = upload?.detected_lang && upload.detected_lang !== lang ? upload.detected_lang : null;
  const languageLabel = (name: string) =>
    options?.languages.find((option) => option.name === name)?.label ?? name;
  const noModel = options !== null && options.models.every((choice) => !choice.model);

  return (
    <Modal title="Thêm sách" onClose={onClose}>
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        hidden
        onChange={(event) => void choose(event.target.files?.[0])}
      />
      {upload ? (
        <div className="file-card">
          <FileText size={24} color="var(--primary)" />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="name">{upload.file_name}</div>
            <div className="muted small">
              {formatBytes(upload.size_bytes)} · {formatNumber(upload.page_count)} trang ·{" "}
              {upload.has_text_layer ? "có lớp văn bản" : "không có lớp văn bản"}
            </div>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={() => input.current?.click()}>
            Đổi file
          </button>
          <Check size={20} color="var(--primary)" />
        </div>
      ) : (
        <div
          className={`dropzone ${drag ? "drag" : ""}`}
          onClick={() => input.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={onDrop}
        >
          {uploading ? (
            <Loader2 className="spin" size={26} />
          ) : (
            <UploadIcon size={26} color="var(--primary)" />
          )}
          <div style={{ marginTop: 8, fontWeight: 600, color: "var(--text)" }}>
            {uploading ? "Đang tải lên…" : "Kéo thả file PDF vào đây hoặc bấm để chọn"}
          </div>
          <div className="small">Sách PDF có lớp văn bản hoặc bản scan</div>
        </div>
      )}
      {upload && !upload.has_text_layer && (
        <div className="notice notice-warning" style={{ marginTop: 12 }}>
          File không có lớp văn bản (bản scan). Chữ sẽ được nhận dạng bằng OCR: không giữ được in nghiêng, in đậm, link,
          và công thức có thể sai, nên hãy rà kỹ ở bước xem lại.
        </div>
      )}
      {upload && (upload.title || upload.author) && (
        <p className="muted" style={{ margin: "14px 0 0" }}>
          Nhận diện từ metadata: {[upload.title, upload.author].filter(Boolean).join(" · ")}
        </p>
      )}
      {upload && (
        <div className="row" style={{ marginTop: 16 }}>
          <label className="field">
            <span className="field-label">Tên sách</span>
            <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="field">
            <span className="field-label">Tác giả</span>
            <input className="input" value={author} onChange={(e) => setAuthor(e.target.value)} />
          </label>
        </div>
      )}
      <div className="row" style={{ marginTop: upload ? 0 : 18 }}>
        <label className="field">
          <span className="field-label">Ngôn ngữ nguồn</span>
          <div className="lang-select">
            <select className="select" value={lang} onChange={(e) => setLang(e.target.value)}>
              {options?.languages.map((option) => (
                <option key={option.name} value={option.name}>
                  {option.label}
                </option>
              ))}
            </select>
            {detected && <span className="chip chip-success">tự nhận diện</span>}
          </div>
          {upload && !upload.detected_lang && (
            <span className="field-hint">Không tự nhận diện được ngôn ngữ của file, hãy chọn đúng ngôn ngữ của sách.</span>
          )}
        </label>
        <div className="field">
          <span className="field-label">Thể loại</span>
          <Segmented
            value={genre}
            onChange={setGenre}
            options={[
              { value: "technical", label: "Kỹ thuật" },
              { value: "literary", label: "Văn học" },
            ]}
          />
        </div>
      </div>
      {mismatch && (
        <div className="notice notice-warning" style={{ marginBottom: 12 }}>
          Nội dung file có vẻ là {languageLabel(mismatch)}, nhưng bạn đang chọn {languageLabel(lang)}. Chọn sai ngôn
          ngữ nguồn sẽ làm bản dịch và thuật ngữ kém đi.{" "}
          <button className="btn btn-ghost btn-xs" onClick={() => setLang(mismatch)}>
            Dùng {languageLabel(mismatch)}
          </button>
        </div>
      )}
      <label className="field" style={{ marginBottom: 0 }}>
        <span className="field-label">Model</span>
        <select className="select" value={model} onChange={(e) => setModel(e.target.value)}>
          {options?.models.map((choice) => (
            <option key={modelKey(choice.profile, choice.model)} value={modelKey(choice.profile, choice.model)}>
              {choice.label} · {choice.model || "chưa chọn model"}
            </option>
          ))}
        </select>
        <span className="field-hint">
          {noModel ? (
            <>
              Chưa chọn model. Vào <a href="#/settings">Cài đặt</a> để chọn.
            </>
          ) : (
            "Có thể đổi model trong lúc đang dịch."
          )}
        </span>
      </label>
      <div className="option-list">
        <OptionRow
          checked={webResearch}
          onChange={setWebResearch}
          title="Tra cứu web"
          hint="Tìm thông tin về cuốn sách (tóm tắt, nhân vật) để dịch đúng ngữ cảnh."
        />
        <OptionRow
          checked={reviewGlossary}
          onChange={setReviewGlossary}
          title="Duyệt thuật ngữ trước khi dịch"
          hint="Dừng sau bước chuẩn bị để bạn xem và sửa thuật ngữ, xưng hô, văn phong."
        />
      </div>
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>
          Hủy
        </button>
        <button
          className="btn btn-primary"
          disabled={!upload || !model || noModel || submitting || !title.trim()}
          onClick={() => void submit()}
        >
          {submitting && <Loader2 className="spin" size={16} />}
          Bắt đầu dịch
        </button>
      </div>
    </Modal>
  );
}

function OptionRow({
  checked,
  onChange,
  title,
  hint,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  title: string;
  hint: string;
}) {
  return (
    <div className="option-row">
      <div>
        <div className="option-title">{title}</div>
        <div className="field-hint">{hint}</div>
      </div>
      <button
        type="button"
        className={`toggle ${checked ? "on" : ""}`}
        aria-pressed={checked}
        aria-label={title}
        onClick={() => onChange(!checked)}
      />
    </div>
  );
}
