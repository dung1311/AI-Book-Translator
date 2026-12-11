/** One translated block in the translation pane, with its inline editor. */

import { Loader2 } from "lucide-react";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { urls, type Block } from "../../api/client";
import { reviewReason } from "../../lib/format";
import { renderInline, type TermHighlight } from "../../lib/inline";

const TABLE = "table";
const IMAGE_TYPES = new Set(["figure", "equation"]);
const MATH_SEGMENT = /\$([^$]+)\$/g;

function cellContent(text: string, block: Block, bookId: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  const inline = (part: string, key: string) => (
    <Fragment key={key}>{renderInline(part, block.marks, (name) => urls.markImage(bookId, block.id, name))}</Fragment>
  );
  let position = 0;
  for (const match of text.matchAll(MATH_SEGMENT)) {
    nodes.push(inline(text.slice(position, match.index), `text${position}`));
    nodes.push(<span key={`tex${match.index}`} dangerouslySetInnerHTML={{ __html: block.math[match[1]] }} />);
    position = match.index + match[0].length;
  }
  nodes.push(inline(text.slice(position), `text${position}`));
  return nodes;
}

function tableView(block: Block, bookId: string): ReactNode {
  const rows = block.source_cells ?? [];
  return (
    <table>
      <tbody>
        {rows.map((row, r) => (
          <tr key={r}>
            {row.map((cell, c) => {
              const text = block.cells?.[r]?.[c] ?? cell.text;
              const content = cellContent(text, block, bookId);
              const props = { key: c, rowSpan: cell.row_span, colSpan: cell.col_span };
              return cell.header ? <th {...props}>{content}</th> : <td {...props}>{content}</td>;
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Render the shown content of a block: translation, or source for failed and skipped blocks. */
export function blockContent(block: Block, bookId: string, terms: TermHighlight | null): ReactNode {
  if (IMAGE_TYPES.has(block.type)) {
    return <img className="figure" src={urls.blockImage(bookId, block.id)} alt="" loading="lazy" />;
  }
  if (block.type === TABLE) return tableView(block, bookId);
  const text = block.status === "translated" && block.translation !== null ? block.translation : block.source;
  const nodes = renderInline(
    text,
    block.marks,
    (name) => urls.markImage(bookId, block.id, name),
    block.status === "translated" ? terms : null,
  );
  if (block.type === "footnote" && block.footnote_label) {
    return (
      <>
        <sup>{block.footnote_label}</sup> {nodes}
      </>
    );
  }
  return nodes;
}

export function BlockView({
  block,
  bookId,
  hot,
  terms,
  busy,
  editing,
  onHover,
  onContextMenu,
  flash,
  onSave,
  onCancel,
  onAccept,
  onEdit,
  onRetranslate,
  onKeepSource,
  register,
}: {
  block: Block;
  bookId: string;
  hot: boolean;
  terms: TermHighlight | null;
  busy: boolean;
  editing: boolean;
  onHover: (blockId: string | null) => void;
  onContextMenu: (event: React.MouseEvent, block: Block) => void;
  flash: boolean;
  onSave: (text: string) => Promise<boolean>;
  onCancel: () => void;
  onAccept: () => void;
  onEdit: () => void;
  onRetranslate: () => void;
  onKeepSource: () => void;
  register: (blockId: string, element: HTMLDivElement | null) => void;
}) {
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const textarea = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (editing) {
      setDraft(block.translation ?? "");
      window.setTimeout(() => {
        const element = textarea.current;
        if (!element) return;
        element.focus();
        element.setSelectionRange(element.value.length, element.value.length);
      }, 0);
    }
  }, [editing, block.translation]);

  const save = async () => {
    setSaving(true);
    const ok = await onSave(draft);
    setSaving(false);
    if (ok) onCancel();
  };

  if (editing) {
    const hasTags = /<\/?[a-z]+\d+\/?>/.test(block.source);
    return (
      <div className="editor" ref={(element) => register(block.id, element)}>
        <textarea
          ref={textarea}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
              event.preventDefault();
              void save();
            } else if (event.key === "Escape") {
              event.preventDefault();
              onCancel();
            }
          }}
        />
        <div className="editor-foot">
          <span className="grow">
            Bản máy dịch được giữ lại trong lịch sử.
            {hasTags && " Giữ nguyên các thẻ như <m1>…</m1>, <fn1/>, <x1/>."}
          </span>
          <button className="btn btn-ghost" onClick={onCancel}>
            Hủy · Esc
          </button>
          <button className="btn btn-primary" disabled={saving || !draft.trim()} onClick={() => void save()}>
            {saving && <Loader2 className="spin" size={16} />}
            Lưu · Ctrl+Enter
          </button>
        </div>
      </div>
    );
  }

  const flagged = block.status === "translated" && block.review.length > 0;
  const failed = block.status === "failed";
  const classes = [
    "tblock",
    `t-${block.type}`,
    hot ? "hot" : "",
    flash ? "flash" : "",
    flagged ? "flagged" : "",
    failed ? "failed" : "",
  ].join(" ");
  return (
    <div
      className={classes}
      ref={(element) => register(block.id, element)}
      data-block={block.id}
      onMouseEnter={() => onHover(block.id)}
      onMouseLeave={() => onHover(null)}
      onContextMenu={(event) => onContextMenu(event, block)}
    >
      {flagged && (
        <div className="reason">
          <span className="chip chip-warning">
            Cần xem lại · {block.review.map(reviewReason).join(", ")}
          </span>
          <button className="btn btn-ghost btn-xs" disabled={busy} onClick={onAccept}>
            Giữ nguyên
          </button>
          <button className="btn btn-ghost btn-xs" disabled={busy} onClick={onEdit}>
            Sửa
          </button>
        </div>
      )}
      {failed && (
        <div className="reason">
          <span className="chip chip-danger" title={block.error ?? undefined}>
            Chưa dịch được · đang hiện bản gốc
          </span>
          <button className="btn btn-ghost btn-xs" disabled={busy} onClick={onRetranslate}>
            Dịch lại
          </button>
          <button className="btn btn-ghost btn-xs" disabled={busy} onClick={onEdit}>
            Sửa
          </button>
          <button className="btn btn-ghost btn-xs" disabled={busy} onClick={onKeepSource}>
            Giữ bản gốc
          </button>
        </div>
      )}
      {busy ? (
        <span className="muted">
          <Loader2 className="spin" size={15} style={{ verticalAlign: "middle" }} /> Đang dịch lại…
        </span>
      ) : (
        blockContent(block, bookId, terms)
      )}
    </div>
  );
}
