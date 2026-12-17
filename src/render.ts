import { TOP_ROWS, BOTTOM_ROWS, type ViewState } from "./view.ts";
import type { NodeKind, WikiNode } from "./wiki.ts";

/** Backend-agnostic cell sink; colors are `#rrggbb`. */
export interface Sink {
  readonly width: number;
  readonly height: number;
  put(x: number, y: number, ch: string, fg: string, bg?: string, bold?: boolean): void;
  text(x: number, y: number, s: string, fg: string, bg?: string, bold?: boolean): void;
  fill(x: number, y: number, w: number, h: number, bg: string): void;
}

export const THEME = {
  bg: "#0b0f14",
  bar: "#1b2330",
  text: "#c9d1d9",
  dim: "#6e7681",
  hi: "#f0f6fc",
  selBg: "#30363d",
  missing: "#ff5f5f",
  root: "#ffffff",
};

const PALETTE = ["#5fafff", "#ffaf5f", "#87d787", "#ffd75f", "#d787d7", "#5fd7d7", "#ff87af", "#afaf5f"];

export const GLYPH: Record<NodeKind, string> = { root: "◉", index: "◆", leaf: "●", missing: "✖" };

export function folderColors(nodes: WikiNode[]): Map<string, string> {
  const folders = [...new Set(nodes.filter((n) => n.kind !== "missing").map((n) => n.folder))].sort();
  const map = new Map<string, string>();
  folders.forEach((f, i) => map.set(f, f === "" ? "#d2a8ff" : PALETTE[i % PALETTE.length]!));
  return map;
}

export function nodeColor(n: WikiNode, colors: Map<string, string>): string {
  if (n.kind === "missing") return THEME.missing;
  if (n.kind === "root") return THEME.root;
  return colors.get(n.folder) ?? THEME.text;
}

export function blend(fg: string, bg: string, t: number): string {
  const p = (h: string, i: number) => parseInt(h.slice(1 + i * 2, 3 + i * 2), 16);
  const c = (i: number) =>
    Math.round(p(bg, i) + (p(fg, i) - p(bg, i)) * t)
      .toString(16)
      .padStart(2, "0");
  return `#${c(0)}${c(1)}${c(2)}`;
}

function truncate(s: string, max: number): string {
  return s.length <= max ? s : `${s.slice(0, Math.max(1, max - 1))}…`;
}

function edgeChar(x0: number, y0: number, x1: number, y1: number): string {
  const dx = Math.abs(x1 - x0);
  const dy = Math.abs(y1 - y0) * 2; // cells are ~2x taller than wide
  if (dy < dx * 0.4) return "─";
  if (dx < dy * 0.4) return "│";
  return (x1 - x0) * (y1 - y0) > 0 ? "╲" : "╱";
}

function line(x0: number, y0: number, x1: number, y1: number, cb: (x: number, y: number) => void): void {
  const dx = Math.abs(x1 - x0);
  const dy = -Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1;
  const sy = y0 < y1 ? 1 : -1;
  let err = dx + dy;
  let x = x0;
  let y = y0;
  for (let guard = 0; guard < 4000; guard++) {
    cb(x, y);
    if (x === x1 && y === y1) break;
    const e2 = 2 * err;
    if (e2 >= dy) {
      err += dy;
      x += sx;
    }
    if (e2 <= dx) {
      err += dx;
      y += sy;
    }
  }
}

export interface FrameInfo {
  labelsDrawn: number;
  labelsTotal: number;
}

/** Draw one full frame: title, legend, edges, nodes, prioritized labels, status, footer. */
export function renderFrame(sink: Sink, state: ViewState): FrameInfo {
  const w = sink.width;
  const h = sink.height;
  const colors = folderColors(state.graph.nodes);
  sink.fill(0, 0, w, h, THEME.bg);

  const sel = state.selectedNode;
  const neighbors = new Set<string>();
  for (const e of state.graph.edges) {
    if (sel && e.from === sel.id) neighbors.add(e.to);
    if (sel && e.to === sel.id) neighbors.add(e.from);
  }

  const top = TOP_ROWS;
  const bottom = h - BOTTOM_ROWS - 1;
  const inView = (x: number, y: number) => x >= 0 && x < w && y >= top && y <= bottom;
  const screen = new Map<string, { x: number; y: number }>();
  for (const n of state.order) {
    const p = state.toScreen(n.id, w, h);
    if (p) screen.set(n.id, p);
  }

  // Edges
  for (const e of state.graph.edges) {
    const a = screen.get(e.from);
    const b = screen.get(e.to);
    const from = state.byId.get(e.from);
    if (!a || !b || !from) continue;
    const touches = !!sel && (e.from === sel.id || e.to === sel.id);
    const base = nodeColor(state.byId.get(e.to) ?? from, colors);
    const color = touches ? THEME.hi : blend(base, THEME.bg, 0.4);
    const ch = edgeChar(a.x, a.y, b.x, b.y);
    line(a.x, a.y, b.x, b.y, (x, y) => {
      if ((x === a.x && y === a.y) || (x === b.x && y === b.y)) return;
      if (inView(x, y)) sink.put(x, y, ch, color, THEME.bg);
    });
  }

  // Nodes
  const occupied = new Set<number>();
  const mark = (x: number, y: number) => occupied.add(y * 10000 + x);
  const isFree = (x: number, y: number) => !occupied.has(y * 10000 + x);
  for (const n of state.order) {
    const p = screen.get(n.id);
    if (!p || !inView(p.x, p.y)) continue;
    const isSel = sel?.id === n.id;
    const color = nodeColor(n, colors);
    const fg = n.kind === "leaf" && !isSel ? blend(color, THEME.bg, 0.85) : color;
    sink.put(p.x, p.y, GLYPH[n.kind], fg, isSel ? THEME.selBg : THEME.bg, n.kind !== "leaf");
    if (isSel) {
      sink.put(p.x - 1, p.y, "[", THEME.hi, THEME.bg, true);
      sink.put(p.x + 1, p.y, "]", THEME.hi, THEME.bg, true);
    }
    for (let dx = -1; dx <= 1; dx++) mark(p.x + dx, p.y);
  }

  // Labels by priority: selected, root, neighbors, index nodes, then by degree.
  const prio = (n: WikiNode): number => {
    const d = state.degree.get(n.id);
    const degree = (d?.in ?? 0) + (d?.out ?? 0);
    if (n.id === sel?.id) return 1000;
    if (n.kind === "root") return 900;
    if (neighbors.has(n.id)) return 500 + degree;
    if (n.kind === "index") return 400 + degree;
    if (n.kind === "missing") return 300;
    return degree;
  };
  const labelNodes = [...state.order].sort((a, b) => prio(b) - prio(a));
  let drawn = 0;
  for (const n of labelNodes) {
    const p = screen.get(n.id);
    if (!p || !inView(p.x, p.y)) continue;
    const isSel = n.id === sel?.id;
    const text = truncate(n.label, isSel || n.kind !== "leaf" ? 28 : 22);
    const len = text.length;
    const spots = [
      { x: p.x + 2, y: p.y },
      { x: p.x - 1 - len, y: p.y },
      { x: p.x - Math.floor(len / 2), y: p.y - 1 },
      { x: p.x - Math.floor(len / 2), y: p.y + 1 },
    ];
    for (const s of spots) {
      if (s.x < 0 || s.x + len > w || !inView(s.x, s.y)) continue;
      let free = true;
      for (let i = -1; i <= len && free; i++) if (!isFree(s.x + i, s.y)) free = false;
      if (!free) continue;
      const color = isSel
        ? THEME.hi
        : n.kind === "leaf"
          ? blend(nodeColor(n, colors), THEME.bg, 0.8)
          : nodeColor(n, colors);
      sink.text(s.x, s.y, text, color, THEME.bg, isSel || n.kind !== "leaf");
      for (let i = -1; i <= len; i++) mark(s.x + i, s.y);
      drawn++;
      break;
    }
  }

  // Title bar
  const g = state.graph;
  const indexes = g.nodes.filter((n) => n.kind === "index" || n.kind === "root").length;
  sink.fill(0, 0, w, 1, THEME.bar);
  sink.text(1, 0, "wiki-graph", THEME.hi, THEME.bar, true);
  sink.text(12, 0, `wiki/${g.rootId}`, THEME.text, THEME.bar);
  const stats = `${g.nodes.length} nodes · ${g.edges.length} edges · ${indexes} indexes · ${g.unresolved.length} unresolved`;
  sink.text(Math.max(12 + g.rootId.length + 8, w - stats.length - 1), 0, stats, THEME.dim, THEME.bar);

  // Legend row
  let lx = 1;
  for (const [role, label] of [["root", "root"], ["index", "index"], ["leaf", "doc"], ["missing", "missing"]] as const) {
    const col = role === "root" ? THEME.root : role === "missing" ? THEME.missing : THEME.text;
    sink.text(lx, 1, GLYPH[role], col, THEME.bg, true);
    sink.text(lx + 2, 1, label, THEME.dim, THEME.bg);
    lx += label.length + 5;
  }
  lx += 1;
  for (const [folder, color] of colors) {
    const name = folder === "" ? "wiki/" : `${folder}/`;
    if (lx + name.length + 3 >= w) break;
    sink.text(lx, 1, "■", color, THEME.bg);
    sink.text(lx + 2, 1, name, THEME.dim, THEME.bg);
    lx += name.length + 4;
  }

  // Status + footer
  sink.fill(0, h - 2, w, 1, THEME.bg);
  if (sel) {
    const d = state.degree.get(sel.id);
    const where = sel.kind === "missing" ? `unresolved link "${sel.label}"` : `wiki/${sel.id}`;
    const info = `▶ ${where} · ${sel.kind} · depth ${sel.depth} · in ${d?.in ?? 0} out ${d?.out ?? 0}`;
    sink.text(1, h - 2, truncate(info, w - 2), nodeColor(sel, colors), THEME.bg, true);
  }
  sink.fill(0, h - 1, w, 1, THEME.bar);
  sink.text(
    1,
    h - 1,
    truncate("Tab/⇧Tab select · hjkl/arrows pan · +/- zoom · f/0 fit · drag pan · wheel zoom · click select · q quit", w - 2),
    THEME.dim,
    THEME.bar,
  );

  return { labelsDrawn: drawn, labelsTotal: state.order.length };
}

/** Plain-text grid sink used by `--print` and tests. */
export class TextSink implements Sink {
  readonly cells: string[][];
  constructor(
    readonly width: number,
    readonly height: number,
  ) {
    this.cells = Array.from({ length: height }, () => Array.from({ length: width }, () => " "));
  }
  put(x: number, y: number, ch: string): void {
    if (x >= 0 && x < this.width && y >= 0 && y < this.height) this.cells[y]![x] = ch;
  }
  text(x: number, y: number, s: string): void {
    let i = 0;
    for (const ch of s) this.put(x + i++, y, ch);
  }
  fill(x: number, y: number, w: number, h: number): void {
    for (let yy = y; yy < y + h; yy++) for (let xx = x; xx < x + w; xx++) this.put(xx, yy, " ");
  }
  toString(): string {
    return this.cells.map((r) => r.join("").replace(/\s+$/, "")).join("\n");
  }
}
