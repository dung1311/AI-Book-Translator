/** Export PDF dialog: quality report, layout choices, re-render and download. */

import { AlertTriangle, ArrowRight, Check, ChevronDown, ChevronRight, Download, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api, urls, type ExportInfo, type Qa } from "../../api/client";
import { Modal, Segmented, errorText, useToast } from "../../components/ui";
import { formatNumber } from "../../lib/format";

function QaNotices({ qa, font }: { qa: Qa; font: string }) {
  const problems: string[] = [];
  const glyphs =
    qa.missing_glyphs.length > 0 ? (
      <div className="notice notice-warning">
        <AlertTriangle size={17} />
        <span className="grow">
          Phông {font} không có {qa.missing_glyphs.length} ký tự ({qa.missing_glyphs.slice(0, 12).join(" ")}
          {qa.missing_glyphs.length > 12 ? " …" : ""}). Các ký tự này được in bằng phông khác của máy, nếu
          máy có phông chứa chúng.
        </span>
      </div>
    ) : null;
  if (qa.blank_pages.length > 0) problems.push(`trang trống: ${qa.blank_pages.join(", ")}`);
  if (qa.overflow_pages.length > 0) problems.push(`tràn lề ở trang ${qa.overflow_pages.join(", ")}`);
  if (qa.stranded_heading_pages.length > 0) {
    problems.push(`tiêu đề nằm sát cuối trang ${qa.stranded_heading_pages.join(", ")}`);
  }
  if (qa.rendered_blocks !== qa.expected_blocks) {
    problems.push(`chỉ có ${formatNumber(qa.rendered_blocks)}/${formatNumber(qa.expected_blocks)} đoạn`);
  }
  if (problems.length === 0) {
    return (
      <>
        <div className="notice notice-success">
          <Check size={17} />
          <span className="grow">
            Bố cục ổn: {glyphs ? "" : "không thiếu font, "}không có trang trống, đủ{" "}
            {formatNumber(qa.expected_blocks)} đoạn · {formatNumber(qa.page_count)} trang.
          </span>
        </div>
        {glyphs}
      </>
    );
  }
  return (
    <>
      <div className="notice notice-danger">
        <AlertTriangle size={17} />
        <span className="grow">Kiểm tra bố cục: {problems.join("; ")}.</span>
      </div>
      {glyphs}
    </>
  );
}

export function ExportDialog({
  bookId,
  onClose,
  onShowReview,
}: {
  bookId: string;
  onClose: () => void;
  onShowReview: () => void;
}) {
  const toast = useToast();
  const [info, setInfo] = useState<ExportInfo | null>(null);
  const [profile, setProfile] = useState("");
  const [paper, setPaper] = useState("");
  const [font, setFont] = useState("");
  const [fontSize, setFontSize] = useState("");
  const [margin, setMargin] = useState("");
  const [custom, setCustom] = useState(false);
  const [running, setRunning] = useState(false);
  const [qa, setQa] = useState<Qa | null>(null);
  const [fresh, setFresh] = useState(false);

  useEffect(() => {
    api
      .exportInfo(bookId)
      .then((value) => {
        setInfo(value);
        setProfile(value.default_profile);
        setPaper(value.default_paper);
        setFont(value.body_fonts[0]);
        setQa(value.qa);
      })
      .catch((error) => toast(errorText(error), true));
  }, [bookId, toast]);

  const run = async () => {
    setRunning(true);
    try {
      const report = await api.exportPdf(bookId, {
        profile,
        paper,
        body_font: font,
        font_size_pt: fontSize ? Number(fontSize.replace(",", ".")) : null,
        margin: margin.trim() || null,
      });
      setQa(report);
      setFresh(true);
      toast("Đã xuất PDF");
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setRunning(false);
    }
  };

  const pending = info ? info.review_count + info.failed_count : 0;
  const metrics = info?.profile_metrics[profile];

  return (
    <Modal title="Xuất PDF tiếng Việt" onClose={onClose} width={540}>
      {!info ? (
        <div className="muted">Đang tải…</div>
      ) : (
        <>
          {qa && <QaNotices qa={qa} font={font} />}
          {pending > 0 && (
            <div className="notice notice-warning">
              <AlertTriangle size={17} />
              <span className="grow">
                Còn {pending} đoạn cần xem lại
                {info.failed_count > 0 ? ` (${info.failed_count} đoạn chưa dịch được, đang in bản gốc)` : ""}.
              </span>
              <button
                className="link-btn"
                style={{ color: "var(--warning)" }}
                onClick={() => {
                  onClose();
                  onShowReview();
                }}
              >
                Xem <ArrowRight size={15} />
              </button>
            </div>
          )}
          <div className="field" style={{ marginTop: 18 }}>
            <span className="field-label">Kiểu dàn trang</span>
            <Segmented
              value={profile}
              onChange={setProfile}
              options={info.profiles.map((p) => ({ value: p.key, label: p.label }))}
            />
          </div>
          <label className="field">
            <span className="field-label">Khổ giấy</span>
            <select className="select" value={paper} onChange={(e) => setPaper(e.target.value)}>
              {info.paper_sizes.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          <button className="link-btn" onClick={() => setCustom(!custom)}>
            Tùy chỉnh phông chữ, cỡ chữ, lề {custom ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
          </button>
          {custom && (
            <div style={{ marginTop: 14 }}>
              <label className="field">
                <span className="field-label">Phông chữ thân bài</span>
                <select className="select" value={font} onChange={(e) => setFont(e.target.value)}>
                  {info.body_fonts.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="row">
                <label className="field">
                  <span className="field-label">Cỡ chữ (pt)</span>
                  <input
                    className="input"
                    inputMode="decimal"
                    placeholder={metrics ? String(metrics.font_size_pt) : ""}
                    value={fontSize}
                    onChange={(e) => setFontSize(e.target.value)}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Lề (trên phải dưới trái)</span>
                  <input
                    className="input"
                    placeholder={metrics ? metrics.margin : ""}
                    value={margin}
                    onChange={(e) => setMargin(e.target.value)}
                  />
                </label>
              </div>
            </div>
          )}
          <div className="modal-foot">
            {fresh && (
              <a className="btn btn-secondary" href={urls.output(bookId, "book.pdf", true)}>
                <Download size={16} /> Tải PDF
              </a>
            )}
            <span className="spacer" />
            <button className="btn btn-ghost" onClick={onClose}>
              {fresh ? "Đóng" : "Hủy"}
            </button>
            <button className="btn btn-primary" disabled={running} onClick={() => void run()}>
              {running && <Loader2 className="spin" size={16} />}
              {running ? "Đang dựng PDF…" : fresh ? "Xuất lại" : "Xuất PDF"}
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}
