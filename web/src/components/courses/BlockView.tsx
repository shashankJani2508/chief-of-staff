"use client";
/**
 * Renders a handwritten-note transcription (Block[]) as plain typed text: never HTML, never redrawn handwriting or diagrams. Every block type
 * from docs/COURSES_CONTRACT.md has a renderer; an unknown type shows an "unsupported block" line and never
 * throws. In edit mode text fields become inputs, checkboxes toggle and any block can be deleted.
 */
import { Trash2 } from "lucide-react";
import type { Block, DiagramEdge, DiagramNode, TreeNode } from "@/lib/types";

export const UNCERTAIN_HINT = "Check against your original";

interface EditProps {
  edit: boolean;
  onChange: (b: Block) => void;
}

function Mark({ show }: { show?: boolean }) {
  if (!show) return null;
  return (
    <span data-testid="uncertain-mark" title={UNCERTAIN_HINT} className="ml-1.5 inline-flex size-4 shrink-0 items-center justify-center rounded-full bg-warning-soft align-middle text-[10px] font-bold text-warning">
      <span aria-hidden>?</span>
      <span className="sr-only">{UNCERTAIN_HINT}</span>
    </span>
  );
}

function Txt({ value, edit, onChange, label, className = "" }: { value: string; edit: boolean; onChange: (v: string) => void; label: string; className?: string }) {
  if (!edit) return <span className={`min-w-0 break-words ${className}`}>{value}</span>;
  return <input aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className={`field !min-h-11 min-w-0 flex-1 !py-1.5 text-[14px] ${className}`} />;
}

function CheckGlyph({ checked, edit, onToggle, label }: { checked: boolean; edit: boolean; onToggle: () => void; label: string }) {
  const glyph = (
    <span aria-hidden className={`text-[20px] leading-none ${checked ? "text-accent" : "text-muted"}`}>
      {checked ? "☑" : "☐"}
    </span>
  );
  if (edit)
    return (
      <button type="button" role="checkbox" aria-checked={checked} aria-label={label} onClick={onToggle} className="flex size-11 shrink-0 items-center justify-center rounded-full hover:bg-sunken">
        {glyph}
      </button>
    );
  return (
    <span role="checkbox" aria-checked={checked} aria-readonly="true" aria-label={`${checked ? "Ticked" : "Not ticked"}: ${label}`} className="inline-flex">
      {glyph}
    </span>
  );
}

// ---- tree ----

function updateNode(n: TreeNode, path: number[], text: string): TreeNode {
  if (path.length === 0) return { ...n, text };
  const [i, ...rest] = path;
  return { ...n, children: (n.children ?? []).map((c, j) => (j === i ? updateNode(c, rest, text) : c)) };
}

function TreeView({ node, edit, path, onText, prefix, last, root }: { node: TreeNode; edit: boolean; path: number[]; onText: (path: number[], v: string) => void; prefix: string; last: boolean; root: boolean }) {
  const kids = Array.isArray(node.children) ? node.children : [];
  const childPrefix = root ? "" : prefix + (last ? "    " : "│   ");
  return (
    <li className="list-none">
      <div className="flex min-h-8 items-start gap-0 leading-8">
        <span aria-hidden className="select-none whitespace-pre text-muted">
          {root ? "" : `${prefix}${last ? "└─ " : "├─ "}`}
        </span>
        <Txt value={String(node.text ?? "")} edit={edit} onChange={(v) => onText(path, v)} label="Tree item" className={root ? "font-semibold" : ""} />
      </div>
      {kids.length > 0 && (
        <ul>
          {kids.map((c, i) => (
            <TreeView key={i} node={c} edit={edit} path={[...path, i]} onText={onText} prefix={childPrefix} last={i === kids.length - 1} root={false} />
          ))}
        </ul>
      )}
    </li>
  );
}

// ---- diagram: typed text only (no redrawing) ----

function DiagramText({ nodes, edges, edit, onChange }: { nodes: DiagramNode[]; edges: DiagramEdge[]; edit: boolean; onChange: (n: DiagramNode[]) => void }) {
  const name = (id: string) => nodes.find((n) => n.id === id)?.text ?? id;
  return (
    <div className="space-y-2 rounded-[14px] border border-line p-3">
      <ul aria-label="Diagram items" className="space-y-1">
        {nodes.map((n, i) => (
          <li key={n.id} className={`flex items-center ${n.boxed ? "font-medium" : ""}`}>
            <span aria-hidden className="mr-2 text-muted">{n.boxed ? "▣" : "•"}</span>
            <Txt value={String(n.text ?? "")} edit={edit} onChange={(v) => onChange(nodes.map((x, j) => (j === i ? { ...x, text: v } : x)))} label="Diagram item" />
          </li>
        ))}
      </ul>
      {edges.length > 0 && (
        <>
          <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-muted">Arrows</p>
          <ul aria-label="Arrows" className="space-y-1">
            {edges.map((e, i) => (
              <li key={i} className="break-words">
                {name(e.from)} {"→"} {name(e.to)}
                {e.label ? ` (${e.label})` : ""}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

// ---- block ----

export function BlockView({ block, edit, onChange }: { block: Block } & EditProps) {
  const b = block as Block & { type: string };
  switch (b.type) {
    case "text": {
      const style = b.style ?? "normal";
      const cls = style === "heading" ? "font-display text-[17px] font-semibold" : style === "underlined" ? "underline underline-offset-4" : style === "struck" ? "line-through text-muted" : "";
      return (
        <p data-block="text" data-style={style} className={`flex flex-wrap items-center ${cls}`}>
          <Txt value={b.text} edit={edit} onChange={(v) => onChange({ ...b, text: v })} label="Text" />
          <Mark show={b.uncertain} />
        </p>
      );
    }
    case "bullet":
      return (
        <div data-block="bullet" className="flex items-start gap-2" style={{ paddingLeft: `${Math.min(4, Math.max(0, b.level || 0)) * 20}px` }}>
          <span aria-hidden className="mt-[9px] size-1.5 shrink-0 rounded-full bg-accent" />
          <Txt value={b.text} edit={edit} onChange={(v) => onChange({ ...b, text: v })} label="Bullet" />
          <Mark show={b.uncertain} />
        </div>
      );
    case "checkbox":
      return (
        <div data-block="checkbox" className="flex items-start gap-2" style={{ paddingLeft: `${Math.min(4, Math.max(0, b.level || 0)) * 20}px` }}>
          <CheckGlyph checked={Boolean(b.checked)} edit={edit} onToggle={() => onChange({ ...b, checked: !b.checked })} label={b.text} />
          <Txt value={b.text} edit={edit} onChange={(v) => onChange({ ...b, text: v })} label="Checkbox text" />
          <Mark show={b.uncertain} />
        </div>
      );
    case "box":
      return (
        <div data-block="box" className="space-y-1.5 rounded-[14px] border-2 border-line-strong p-3">
          {(Array.isArray(b.children) ? b.children : []).map((c, i, all) => (
            <BlockView
              key={i}
              block={c}
              edit={edit}
              onChange={(nc) => onChange({ ...b, children: all.map((x, j) => (j === i ? nc : x)) })}
            />
          ))}
        </div>
      );
    case "table": {
      const rows = Array.isArray(b.rows) ? b.rows : [];
      return (
        <div data-block="table" className="max-w-full overflow-x-auto rounded-[14px] border border-line">
          <table className="w-full border-collapse text-[13.5px]">
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className="border-b border-line last:border-0">
                  {(Array.isArray(r) ? r : []).map((cell, j) => (
                    <td key={j} className="min-w-20 border-r border-line p-2 align-top last:border-0">
                      <Txt
                        value={String(cell ?? "")}
                        edit={edit}
                        label={`Row ${i + 1} column ${j + 1}`}
                        onChange={(v) => onChange({ ...b, rows: rows.map((rr, ri) => (ri === i ? rr.map((c, ci) => (ci === j ? v : c)) : rr)) })}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    case "tree":
      return b.root ? (
        <ul data-block="tree" aria-label="Tree" className="rounded-[14px] border border-line p-3">
          <TreeView node={b.root} edit={edit} path={[]} prefix="" last root onText={(path, v) => onChange({ ...b, root: updateNode(b.root, path, v) })} />
        </ul>
      ) : null;
    case "diagram":
      return (
        <div data-block="diagram">
          <DiagramText nodes={Array.isArray(b.nodes) ? b.nodes : []} edges={Array.isArray(b.edges) ? b.edges : []} edit={edit} onChange={(nodes) => onChange({ ...b, nodes })} />
        </div>
      );
    case "drawing":
      return (
        <p data-block="drawing" className="flex items-center italic text-muted">
          <Txt value={String(b.note ?? "")} edit={edit} onChange={(v) => onChange({ ...b, note: v })} label="Drawing description" />
        </p>
      );
    default:
      return (
        <p data-block="unsupported" className="text-[13px] italic text-muted">
          Unsupported block
        </p>
      );
  }
}

export function hasUncertain(blocks: Block[]): boolean {
  return blocks.some((b) => {
    const x = b as { uncertain?: boolean; children?: Block[] };
    return Boolean(x.uncertain) || (Array.isArray(x.children) && hasUncertain(x.children));
  });
}

export function BlockList({ blocks, edit, onChange, onDelete }: { blocks: Block[]; edit: boolean; onChange: (i: number, b: Block) => void; onDelete: (i: number) => void }) {
  return (
    <div className="space-y-2.5" data-testid="note-blocks">
      {blocks.map((b, i) => (
        <div key={i} className="flex items-start gap-1">
          <div className="min-w-0 flex-1">
            <BlockView block={b} edit={edit} onChange={(nb) => onChange(i, nb)} />
          </div>
          {edit && (
            <button type="button" aria-label={`Delete block ${i + 1}`} onClick={() => onDelete(i)} className="flex size-11 shrink-0 items-center justify-center rounded-full text-muted hover:bg-danger-soft hover:text-danger">
              <Trash2 aria-hidden className="size-4" />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
