/** Dialog listing the revisions of a block. */

import { useEffect, useState } from "react";
import { api, type Revision } from "../../api/client";
import { Modal, errorText, useToast } from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { plainText } from "../../lib/inline";

const KIND_LABELS: Record<Revision["kind"], string> = {
  manual: "Sửa tay",
  retranslate: "Model dịch lại",
};

function RestoreButton({ text, current, onRestore }: { text: string; current: string | null; onRestore: (text: string) => void }) {
  if (text === current) return <span className="chip chip-neutral">Đang dùng</span>;
  return (
    <button className="btn btn-ghost btn-xs" onClick={() => onRestore(text)}>
      Dùng bản này
    </button>
  );
}

export function HistoryDialog({
  bookId,
  blockId,
  current,
  onRestore,
  onClose,
}: {
  bookId: string;
  blockId: string;
  current: string | null;
  onRestore: (text: string) => void;
  onClose: () => void;
}) {
  const toast = useToast();
  const [revisions, setRevisions] = useState<Revision[] | null>(null);

  useEffect(() => {
    api
      .history(bookId, blockId)
      .then(setRevisions)
      .catch((error) => toast(errorText(error), true));
  }, [bookId, blockId, toast]);

  return (
    <Modal title="Lịch sử chỉnh sửa" onClose={onClose} width={620}>
      {revisions === null && <div className="muted">Đang tải…</div>}
      {revisions?.length === 0 && (
        <div className="muted">Đoạn này chưa được sửa. Bản hiện tại là bản dịch đầu tiên của model.</div>
      )}
      {revisions?.map((revision) => (
        <div key={revision.id} className="history-item">
          <div className="small muted" style={{ marginBottom: 6 }}>
            <span className={`chip ${revision.kind === "manual" ? "chip-success" : "chip-neutral"}`}>
              {KIND_LABELS[revision.kind]}
            </span>{" "}
            {formatDateTime(revision.created_at)}
            {revision.note ? ` · ${revision.note}` : ""}
          </div>
          {revision.previous_text !== null && (
            <div className="small history-row">
              <del>{plainText(revision.previous_text)}</del>
              <RestoreButton text={revision.previous_text} current={current} onRestore={onRestore} />
            </div>
          )}
          <div className="history-row" style={{ marginTop: 4 }}>
            {revision.text === null ? (
              <em className="muted">Model không dịch được</em>
            ) : (
              <>
                <span>{plainText(revision.text)}</span>
                <RestoreButton text={revision.text} current={current} onRestore={onRestore} />
              </>
            )}
          </div>
        </div>
      ))}
    </Modal>
  );
}
