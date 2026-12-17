import type { WikiGraph } from "./wiki.ts";

export interface Point {
  x: number;
  y: number;
}

export interface LayoutOptions {
  seed?: number;
  iterations?: number;
  /** Ideal edge length in world units. */
  k?: number;
}

/** Small deterministic PRNG so layouts are reproducible. */
export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Seeded Fruchterman-Reingold layout with folder cohesion: nodes of the same folder
 * are gently pulled to their folder centroid so clusters emerge organically.
 */
export function layoutGraph(graph: WikiGraph, opts: LayoutOptions = {}): Map<string, Point> {
  const rand = mulberry32(opts.seed ?? 42);
  const iterations = opts.iterations ?? 500;
  const k = opts.k ?? 4;
  const nodes = graph.nodes;
  const n = nodes.length;
  const pos: Point[] = [];
  const index = new Map<string, number>();

  const folders = [...new Set(nodes.map((nd) => nd.folder))].sort();
  nodes.forEach((nd, i) => {
    index.set(nd.id, i);
    if (nd.kind === "root") {
      pos.push({ x: 0, y: 0 });
      return;
    }
    const sector = folders.indexOf(nd.folder);
    const angle = ((sector + 0.5) / folders.length) * Math.PI * 2 + (rand() - 0.5) * 1.1;
    const radius = k * (0.8 + nd.depth * 1.2) * (0.7 + rand() * 0.6);
    pos.push({ x: Math.cos(angle) * radius, y: Math.sin(angle) * radius * 0.7 });
  });

  const links = graph.edges
    .map((e) => [index.get(e.from), index.get(e.to)] as const)
    .filter((l): l is readonly [number, number] => l[0] !== undefined && l[1] !== undefined);

  const dx = new Float64Array(n);
  const dy = new Float64Array(n);

  for (let it = 0; it < iterations; it++) {
    const temp = k * 0.6 * (1 - it / iterations) + 0.01;
    dx.fill(0);
    dy.fill(0);

    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        let ex = pos[i]!.x - pos[j]!.x;
        let ey = pos[i]!.y - pos[j]!.y;
        let d2 = ex * ex + ey * ey;
        if (d2 < 1e-4) {
          ex = rand() - 0.5;
          ey = rand() - 0.5;
          d2 = ex * ex + ey * ey + 1e-4;
        }
        const d = Math.sqrt(d2);
        const f = (k * k) / d2;
        dx[i]! += (ex / d) * f * d;
        dy[i]! += (ey / d) * f * d;
        dx[j]! -= (ex / d) * f * d;
        dy[j]! -= (ey / d) * f * d;
      }
    }

    for (const [a, b] of links) {
      const ex = pos[a]!.x - pos[b]!.x;
      const ey = pos[a]!.y - pos[b]!.y;
      const d = Math.sqrt(ex * ex + ey * ey) + 1e-6;
      const f = (d * d) / k / d;
      dx[a]! -= ex * f;
      dy[a]! -= ey * f;
      dx[b]! += ex * f;
      dy[b]! += ey * f;
    }

    // Folder cohesion + weak gravity.
    const sums = new Map<string, { x: number; y: number; c: number }>();
    nodes.forEach((nd, i) => {
      if (nd.kind === "missing") return;
      const s = sums.get(nd.folder) ?? { x: 0, y: 0, c: 0 };
      s.x += pos[i]!.x;
      s.y += pos[i]!.y;
      s.c++;
      sums.set(nd.folder, s);
    });
    nodes.forEach((nd, i) => {
      const s = sums.get(nd.folder);
      if (s && nd.kind !== "missing" && nd.folder !== "") {
        dx[i]! += (s.x / s.c - pos[i]!.x) * 0.9;
        dy[i]! += (s.y / s.c - pos[i]!.y) * 0.9;
      }
      dx[i]! -= pos[i]!.x * 0.15;
      dy[i]! -= pos[i]!.y * 0.15;
    });

    for (let i = 0; i < n; i++) {
      const len = Math.hypot(dx[i]!, dy[i]!);
      if (len > 0) {
        const step = Math.min(len, temp);
        pos[i]!.x += (dx[i]! / len) * step;
        pos[i]!.y += (dy[i]! / len) * step;
      }
    }
  }

  // Re-center on the root so the tree start is the visual origin.
  const root = pos[index.get(graph.rootId) ?? 0] ?? { x: 0, y: 0 };
  const out = new Map<string, Point>();
  nodes.forEach((nd, i) => out.set(nd.id, { x: pos[i]!.x - root.x, y: pos[i]!.y - root.y }));
  return out;
}

/** Smallest distance between any two nodes (self-check for overlap). */
export function minNodeDistance(pos: Map<string, Point>): number {
  const pts = [...pos.values()];
  let best = Infinity;
  for (let i = 0; i < pts.length; i++) {
    for (let j = i + 1; j < pts.length; j++) {
      best = Math.min(best, Math.hypot(pts[i]!.x - pts[j]!.x, pts[i]!.y - pts[j]!.y));
    }
  }
  return best;
}
