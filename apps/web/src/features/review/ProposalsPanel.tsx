/** Side panel listing proposed translations with a word diff, to accept or reject one by one or all at once. */

import { AlertTriangle, Check, Loader2, X } from "lucide-react";
import { useState } from "react";
import { api, type Proposal } from "../../api/client";
import { errorText, useToast } from "../../components/ui";
import { formatNumber } from "../../lib/format";
import { wordDiff } from "../../lib/diff";

export function ProposalsPanel({
  bookId,
  proposals,
  onChanged,
  onClose,
  onJump,
}: {
  bookId: string;
  proposals: Proposal[];
  onChanged: () => Promise<void>;
  onClose: () => void;
  onJump: (blockId: string) => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const fresh = proposals.filter((proposal) => !proposal.stale);

  const decide = async (ids: number[], accept: boolean) => {
    if (ids.length === 0) return;
    setBusy(true);
    try {
      if (accept) {
        const result = await api.acceptProposals(bookId, ids);
        toast(
          result.stale > 0
            ? `Đã nhận ${formatNumber(result.applied)} đoạn; ${formatNumber(result.stale)} đoạn đã thay đổi nên chưa nhận`
            : `Đã nhận ${formatNumber(result.applied)} đoạn`,
        );
      } else {
        await api.rejectProposals(bookId, ids);
        toast(`Đã bỏ ${formatNumber(ids.length)} đề xuất`);
      }
      await onChanged();
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside className="side">
      <div className="side-head">
        <h2 style={{ fontSize: 17 }}>Đề xuất thay đổi</h2>
        <div className="spacer" />
        <button className="icon-btn" onClick={onClose} aria-label="Đóng">
          <X size={19} />
        </button>
      </div>
      <div className="side-body">
        {proposals.length === 0 ? (
          <div className="muted small" style={{ padding: "18px 4px" }}>
            Không còn đề xuất nào.
          </div>
        ) : (
          <div className="proposal-actions">
            <button
              className="btn btn-primary"
              disabled={busy || fresh.length === 0}
              onClick={() => void decide(fresh.map((proposal) => proposal.id), true)}
            >
              {busy ? <Loader2 className="spin" size={16} /> : <Check size={16} />}
              Nhận tất cả ({formatNumber(fresh.length)})
            </button>
            <button
              className="btn btn-secondary"
              disabled={busy}
              onClick={() => void decide(proposals.map((proposal) => proposal.id), false)}
            >
              Bỏ tất cả
            </button>
          </div>
        )}
        {proposals.map((proposal) => (
          <div key={proposal.id} className="proposal">
            <button className="proposal-head" onClick={() => onJump(proposal.block_id)} title="Tới đoạn này">
              <span>Trang {proposal.page}</span>
              <span className="muted">· {proposal.note}</span>
            </button>
            {proposal.stale && (
              <div className="notice notice-warning">
                <AlertTriangle size={16} />
                <span className="grow">Đoạn đã thay đổi sau khi đề xuất; chỉ có thể bỏ.</span>
              </div>
            )}
            <div className="proposal-diff">
              {wordDiff(proposal.before ?? "", proposal.after).map((part, index) =>
                part.kind === "same" ? (
                  <span key={index}>{part.text}</span>
                ) : part.kind === "removed" ? (
                  <del key={index}>{part.text}</del>
                ) : (
                  <ins key={index}>{part.text}</ins>
                ),
              )}
            </div>
            <div className="proposal-buttons">
              <button
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => void decide([proposal.id], false)}
              >
                Bỏ
              </button>
              <button
                className="btn btn-secondary"
                disabled={busy || proposal.stale}
                onClick={() => void decide([proposal.id], true)}
              >
                <Check size={15} /> Nhận
              </button>
            </div>
          </div>
        ))}
      </div>
    </aside>
  );
}
