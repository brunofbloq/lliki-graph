import type { Point } from "./layout.ts";
import type { WikiGraph, WikiNode } from "./wiki.ts";

export const TOP_ROWS = 2;
export const BOTTOM_ROWS = 2;

export class ViewState {
  cx = 0;
  cy = 0;
  zoom = 1;
  selected = 0;
  readonly order: WikiNode[];
  readonly byId = new Map<string, WikiNode>();
  readonly degree = new Map<string, { in: number; out: number }>();

  constructor(
    readonly graph: WikiGraph,
    readonly pos: Map<string, Point>,
  ) {
    this.order = graph.nodes;
    for (const n of graph.nodes) {
      this.byId.set(n.id, n);
      this.degree.set(n.id, { in: 0, out: 0 });
    }
    for (const e of graph.edges) {
      this.degree.get(e.from)!.out++;
      this.degree.get(e.to)!.in++;
    }
  }

  get selectedNode(): WikiNode | undefined {
    return this.order[this.selected];
  }

  viewportHeight(h: number): number {
    return Math.max(1, h - TOP_ROWS - BOTTOM_ROWS);
  }

  /** Frame all nodes inside the viewport. */
  fit(w: number, h: number): void {
    const pts = [...this.pos.values()];
    if (pts.length === 0) return;
    const xs = pts.map((p) => p.x);
    const ys = pts.map((p) => p.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    this.cx = (minX + maxX) / 2;
    this.cy = (minY + maxY) / 2;
    const bw = Math.max(maxX - minX, 1);
    const bh = Math.max(maxY - minY, 1);
    const zx = (w - 24) / (2 * bw);
    const zy = (this.viewportHeight(h) - 4) / bh;
    this.zoom = clamp(Math.min(zx, zy), 0.1, 12);
  }

  toScreen(id: string, w: number, h: number): { x: number; y: number } | undefined {
    const p = this.pos.get(id);
    if (!p) return undefined;
    return {
      x: Math.round(w / 2 + (p.x - this.cx) * this.zoom * 2),
      y: Math.round(TOP_ROWS + this.viewportHeight(h) / 2 + (p.y - this.cy) * this.zoom),
    };
  }

  /** Pan by screen cells. */
  pan(dxCells: number, dyCells: number): void {
    this.cx += dxCells / (this.zoom * 2);
    this.cy += dyCells / this.zoom;
  }

  zoomBy(factor: number): void {
    this.zoom = clamp(this.zoom * factor, 0.1, 12);
  }

  select(delta: number, w: number, h: number): void {
    const n = this.order.length;
    if (n === 0) return;
    this.selected = (((this.selected + delta) % n) + n) % n;
    this.reveal(w, h);
  }

  selectId(id: string, w: number, h: number): void {
    const i = this.order.findIndex((n) => n.id === id);
    if (i >= 0) {
      this.selected = i;
      this.reveal(w, h);
    }
  }

  /** Re-center on the selected node when it falls outside the viewport. */
  reveal(w: number, h: number): void {
    const sel = this.selectedNode;
    const p = sel && this.toScreen(sel.id, w, h);
    if (!sel || !p) return;
    const inside = p.x >= 4 && p.x < w - 4 && p.y >= TOP_ROWS + 1 && p.y < h - BOTTOM_ROWS - 1;
    if (!inside) {
      const wp = this.pos.get(sel.id)!;
      this.cx = wp.x;
      this.cy = wp.y;
    }
  }

  /** Nearest node within a small screen-cell radius. */
  pick(sx: number, sy: number, w: number, h: number): string | undefined {
    let best: string | undefined;
    let bestD = Infinity;
    for (const n of this.order) {
      const p = this.toScreen(n.id, w, h);
      if (!p) continue;
      const ddx = Math.abs(p.x - sx);
      const ddy = Math.abs(p.y - sy);
      if (ddx <= 2 && ddy <= 1) {
        const d = ddx / 2 + ddy;
        if (d < bestD) {
          bestD = d;
          best = n.id;
        }
      }
    }
    return best;
  }
}

export function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}
