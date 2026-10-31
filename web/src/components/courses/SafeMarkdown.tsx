/**
 * A tiny, safe Markdown renderer for Circleback notes. It builds React elements only: every piece of
 * text is a React text node (escaped), there is no raw HTML and no dangerouslySetInnerHTML. Supports
 * headings, paragraphs, bullet/numbered lists, **bold**, *italic*, `code` and [links](url). Links are
 * only rendered when the URL is http or https; anything else (javascript:, data:, ...) shows as plain text.
 */
import type { ReactNode } from "react";

/** Returns the URL when it is an absolute http(s) URL, else null. */
export function safeUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url.trim());
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

const INLINE = /\[([^\]\n]+)\]\(([^)\s]+)\)|\*\*([^*\n]+)\*\*|__([^_\n]+)__|`([^`\n]+)`|\*([^*\s][^*\n]*)\*|(?<![A-Za-z0-9])_([^_\s][^_\n]*)_(?![A-Za-z0-9])/;

function inline(text: string, keyBase: string, depth = 0): ReactNode[] {
  const out: ReactNode[] = [];
  let rest = text;
  let n = 0;
  while (rest) {
    const m = INLINE.exec(rest);
    if (!m) {
      out.push(rest);
      break;
    }
    if (m.index > 0) out.push(rest.slice(0, m.index));
    const key = `${keyBase}-${n++}`;
    if (m[1] !== undefined) {
      const href = safeUrl(m[2]);
      out.push(
        href ? (
          <a key={key} href={href} target="_blank" rel="noopener noreferrer" className="font-medium text-accent underline underline-offset-2 break-words">
            {m[1]}
          </a>
        ) : (
          <span key={key}>{m[1]}</span>
        ),
      );
    } else if (m[3] !== undefined || m[4] !== undefined) {
      const t = (m[3] ?? m[4]) as string;
      out.push(<strong key={key}>{depth < 2 ? inline(t, key, depth + 1) : t}</strong>);
    } else if (m[5] !== undefined) {
      out.push(
        <code key={key} className="rounded-md bg-sunken px-1.5 py-px text-[0.92em]">
          {m[5]}
        </code>,
      );
    } else {
      const t = (m[6] ?? m[7]) as string;
      out.push(<em key={key}>{depth < 2 ? inline(t, key, depth + 1) : t}</em>);
    }
    rest = rest.slice(m.index + m[0].length);
  }
  return out;
}

type Block = { t: "h"; level: number; text: string } | { t: "p"; text: string } | { t: "ul" | "ol"; items: string[] };

function parse(md: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  let list: { t: "ul" | "ol"; items: string[] } | null = null;
  const flushPara = () => {
    if (para.length) blocks.push({ t: "p", text: para.join(" ") });
    para = [];
  };
  const flushList = () => {
    if (list) blocks.push(list);
    list = null;
  };
  for (const raw of md.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trimEnd();
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    const li = /^\s*(?:([-*+])|(\d+)[.)])\s+(.*)$/.exec(line);
    if (!line.trim()) {
      flushPara();
      flushList();
    } else if (h) {
      flushPara();
      flushList();
      blocks.push({ t: "h", level: h[1].length, text: h[2] });
    } else if (li) {
      flushPara();
      const kind = li[1] ? "ul" : "ol";
      if (!list || list.t !== kind) {
        flushList();
        list = { t: kind, items: [] };
      }
      list.items.push(li[3]);
    } else if (list && /^\s{2,}\S/.test(line)) {
      list.items[list.items.length - 1] += ` ${line.trim()}`;
    } else {
      flushList();
      para.push(line.trim());
    }
  }
  flushPara();
  flushList();
  return blocks;
}

export function SafeMarkdown({ text, className = "" }: { text: string; className?: string }) {
  const blocks = parse(text);
  return (
    <div className={`space-y-2.5 break-words text-[14px] leading-relaxed ${className}`} data-testid="safe-markdown">
      {blocks.map((b, i) => {
        const key = `b${i}`;
        if (b.t === "h")
          return (
            <p key={key} role="heading" aria-level={Math.min(6, b.level + 3)} className="pt-1 text-[13px] font-semibold uppercase tracking-[0.06em] text-text">
              {inline(b.text, key)}
            </p>
          );
        if (b.t === "p") return <p key={key}>{inline(b.text, key)}</p>;
        const Tag = b.t;
        return (
          <Tag key={key} className={`space-y-1 pl-5 ${b.t === "ul" ? "list-disc" : "list-decimal"} marker:text-accent`}>
            {b.items.map((it, j) => (
              <li key={j}>{inline(it, `${key}-${j}`)}</li>
            ))}
          </Tag>
        );
      })}
    </div>
  );
}
