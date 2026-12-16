/** Navigation column of the review screen: table of contents and blocks to review. */

import { AlertTriangle, Flag, ListTree, X, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Block } from "../../api/client";
import { formatNumber } from "../../lib/format";
import { plainText } from "../../lib/inline";

type Tab = "toc" | "review";

const SNIPPET_CHARS = 110;
const DEPTH: Record<string, number> = { chapter: 0, section: 1, heading: 2 };

/**
 * Lists the headings and the failed or flagged blocks of a book; clicking an entry
 * shows it in both the source PDF and the translation.
 *
 * @param headings Heading blocks in reading order.
 * @param flagged Failed blocks and translated blocks with review reasons.
 * @param structured Whether headings carry chapter and section levels.
 * @param current Id of the heading of the section in view.
 * @param hot Id of the block under the pointer or last selected.
 * @param label Returns the text shown for a heading.
 * @param page Returns the first source page of a block.
 * @param onJump Called with a block id to show.
 * @param onClose Called to hide the column.
 */
export function NavPanel({
  headings,
  flagged,
  structured,
  current,
  hot,
  label,
  page,
  onJump,
  onClose,
}: {
  headings: Block[];
  flagged: Block[];
  structured: boolean;
  current: string;
  hot: string | null;
  label: (block: Block) => string;
  page: (block: Block) => number;
  onJump: (id: string) => void;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>(headings.length > 0 ? "toc" : "review");
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (tab !== "toc") return;
    const element = listRef.current?.querySelector<HTMLElement>(".nav-item.current");
    element?.scrollIntoView({ block: "nearest" });
  }, [tab, current]);

  return (
    <aside className="nav-panel">
      <div className="nav-head">
        <div className="nav-tabs" role="tablist">
          <button
            role="tab"
            aria-selected={tab === "toc"}
            className={`nav-tab ${tab === "toc" ? "on" : ""}`}
            onClick={() => setTab("toc")}
          >
            <ListTree size={15} /> Mục lục
          </button>
          <button
            role="tab"
            aria-selected={tab === "review"}
            className={`nav-tab ${tab === "review" ? "on" : ""}`}
            onClick={() => setTab("review")}
          >
            <Flag size={15} /> Cần xem lại
            <span className="nav-count">{formatNumber(flagged.length)}</span>
          </button>
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="Ẩn cột điều hướng">
          <X size={17} />
        </button>
      </div>
      <div className="nav-list" ref={listRef}>
        {tab === "toc" &&
          (headings.length === 0 ? (
            <div className="muted small nav-empty">Sách không có tiêu đề chương hay mục.</div>
          ) : (
            headings.map((block) => (
              <button
                key={block.id}
                className={`nav-item ${block.id === current ? "current" : ""} ${block.id === hot ? "hot" : ""}`}
                style={{ paddingLeft: 12 + (structured ? (DEPTH[block.type] ?? 0) * 14 : 0) }}
                onClick={() => onJump(block.id)}
              >
                <span className={`nav-title ${block.type === "chapter" ? "chapter" : ""}`}>{label(block)}</span>
                <span className="nav-page">{page(block)}</span>
              </button>
            ))
          ))}
        {tab === "review" &&
          (flagged.length === 0 ? (
            <div className="muted small nav-empty">Không còn đoạn cần xem lại.</div>
          ) : (
            flagged.map((block) => {
              const failed = block.status === "failed";
              const source = plainText(block.source);
              return (
                <button
                  key={block.id}
                  className={`nav-item nav-flag ${block.id === hot ? "hot" : ""}`}
                  onClick={() => onJump(block.id)}
                >
                  <span className="nav-flag-head">
                    {failed ? (
                      <XCircle size={14} className="nav-icon-failed" />
                    ) : (
                      <AlertTriangle size={14} className="nav-icon-review" />
                    )}
                    <span className="nav-reason">{failed ? "Dịch lỗi" : block.review.join(" · ")}</span>
                    <span className="nav-page">Tr. {page(block)}</span>
                  </span>
                  <span className="nav-snippet">
                    {source.length > SNIPPET_CHARS ? `${source.slice(0, SNIPPET_CHARS)}…` : source}
                  </span>
                </button>
              );
            })
          ))}
      </div>
    </aside>
  );
}
