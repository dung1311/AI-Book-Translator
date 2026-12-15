/** Rendering of block text with inline placeholders as React nodes. */

import type { ReactNode } from "react";
import type { Mark } from "../api/client";

const TAG = /<(\/?)([A-Za-z][A-Za-z0-9_]*)(\/?)>/g;

export interface TermHighlight {
  pattern: RegExp;
  title: (match: string) => string;
}

interface Frame {
  name: string;
  children: ReactNode[];
}

function highlight(text: string, terms: TermHighlight | null, key: string): ReactNode[] {
  if (!terms || !text) return [text];
  const parts: ReactNode[] = [];
  let last = 0;
  let index = 0;
  for (const match of text.matchAll(terms.pattern)) {
    const start = match.index ?? 0;
    if (start > last) parts.push(text.slice(last, start));
    parts.push(
      <span key={`${key}-t${index++}`} className="term" title={terms.title(match[0])}>
        {match[0]}
      </span>,
    );
    last = start + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

/**
 * Convert text with placeholders into React nodes.
 *
 * Paired marks become emphasis, strong text or links; self-closing marks become footnote
 * references or formula images. Tag-shaped tokens without a mark are shown as text.
 */
export function renderInline(
  text: string,
  marks: Record<string, Mark>,
  mathUrl: (name: string) => string,
  terms: TermHighlight | null = null,
): ReactNode[] {
  const root: Frame = { name: "", children: [] };
  const stack: Frame[] = [root];
  let position = 0;
  let key = 0;
  const push = (node: ReactNode) => stack[stack.length - 1].children.push(node);
  for (const match of text.matchAll(TAG)) {
    const [token, closing, name, selfClosing] = match;
    const mark = marks[name];
    if (!mark) continue;
    const start = match.index ?? 0;
    for (const node of highlight(text.slice(position, start), terms, `h${key++}`)) push(node);
    position = start + token.length;
    if (selfClosing) {
      if (mark.kind === "math") {
        push(<img key={`m${key++}`} className="math" src={mathUrl(name)} alt="" />);
      } else if (mark.kind === "footnote_ref") {
        push(
          <sup key={`f${key++}`} className="fnref">
            {mark.label}
          </sup>,
        );
      }
    } else if (closing) {
      const frame = stack.length > 1 ? stack.pop() : undefined;
      if (!frame) continue;
      const children = frame.children;
      const k = `p${key++}`;
      const frameMark = marks[frame.name];
      if (frameMark?.kind === "italic") push(<em key={k}>{children}</em>);
      else if (frameMark?.kind === "bold") push(<strong key={k}>{children}</strong>);
      else if (frameMark?.kind === "code") push(<code key={k}>{children}</code>);
      else if (frameMark?.kind === "link" && frameMark.href)
        push(
          <a key={k} href={frameMark.href} target="_blank" rel="noreferrer">
            {children}
          </a>,
        );
      else push(<span key={k}>{children}</span>);
    } else {
      stack.push({ name, children: [] });
    }
  }
  for (const node of highlight(text.slice(position), terms, `h${key++}`)) push(node);
  while (stack.length > 1) {
    const frame = stack.pop()!;
    stack[stack.length - 1].children.push(...frame.children);
  }
  return root.children;
}

/** Remove placeholder tags from a text. */
export function plainText(text: string): string {
  return text.replace(TAG, "");
}

export function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
