import { afterAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { layoutGraph } from "../src/layout.ts";
import {
  FOV,
  OrbitCamera,
  buildSceneModel,
  fitDistance,
  labelPriority,
  neighborIds,
  pickCell,
  placeLabels,
  projectPoint,
} from "../src/scene.ts";
import { findWikiDir, loadWikiGraph } from "../src/wiki.ts";

const made: string[] = [];
function makeWiki(files: Record<string, string>): string {
  const dir = mkdtempSync(join(tmpdir(), "wiki-graph-scene-"));
  made.push(dir);
  for (const [rel, body] of Object.entries(files)) {
    const p = join(dir, rel);
    mkdirSync(dirname(p), { recursive: true });
    writeFileSync(p, body);
  }
  return dir;
}
afterAll(() => {
  for (const d of made) rmSync(d, { recursive: true, force: true });
});

const repo = makeWiki({
  "wiki/wiki-index.md": "[[docs/docs-index]] [[notes/notes-index]] [[ghost]]",
  "wiki/docs/docs-index.md": "[[guide]] [[faq]]",
  "wiki/docs/guide.md": "",
  "wiki/docs/faq.md": "",
  "wiki/notes/notes-index.md": "[[todo]]",
  "wiki/notes/todo.md": "",
});
const graph = loadWikiGraph(findWikiDir(repo));
const pos = layoutGraph(graph, { seed: 3 });

describe("buildSceneModel", () => {
  test("is deterministic, finite, keeps x/y from the layout and roots at the origin", () => {
    const a = buildSceneModel(graph, pos, 5);
    const b = buildSceneModel(graph, pos, 5);
    expect(a.nodes.map((n) => n.pos)).toEqual(b.nodes.map((n) => n.pos));
    for (const n of a.nodes) {
      expect([n.pos.x, n.pos.y, n.pos.z].every(Number.isFinite)).toBe(true);
      expect(n.pos.x).toBe(pos.get(n.id)!.x);
      expect(n.pos.y).toBe(pos.get(n.id)!.y);
    }
    expect(a.byId.get("wiki-index.md")!.pos).toEqual({ x: 0, y: 0, z: 0 });
    expect(a.nodes.length).toBe(graph.nodes.length);
    expect(a.edges.length).toBe(graph.edges.length);
    expect(a.extent).toBeGreaterThan(0);
    // depth spreads nodes in z
    expect(new Set(a.nodes.map((n) => Math.sign(n.pos.z))).size).toBeGreaterThan(1);
  });
});

describe("OrbitCamera", () => {
  const home = fitDistance(10);

  test("position sits `distance` from the target; basis is orthonormal", () => {
    const c = new OrbitCamera(home, 10);
    const p = c.position();
    expect(Math.hypot(p.x, p.y, p.z)).toBeCloseTo(home, 6);
    const dot = (a: { x: number; y: number; z: number }, b: { x: number; y: number; z: number }) =>
      a.x * b.x + a.y * b.y + a.z * b.z;
    const f = c.forward();
    const r = c.right();
    const u = c.up();
    expect(dot(f, f)).toBeCloseTo(1, 9);
    expect(dot(f, r)).toBeCloseTo(0, 9);
    expect(dot(f, u)).toBeCloseTo(0, 9);
    expect(dot(r, u)).toBeCloseTo(0, 9);
    expect(u.y).toBeGreaterThan(0);
  });

  test("rotate clamps pitch, zoom clamps distance, reset restores the home view", () => {
    const c = new OrbitCamera(home, 10);
    c.rotate(5, 1000);
    expect(c.pitch).toBeLessThanOrEqual(1.45);
    c.rotate(0, -1000);
    expect(c.pitch).toBeGreaterThanOrEqual(-1.45);
    for (let i = 0; i < 100; i++) c.zoomBy(2);
    expect(c.distance).toBe(c.minDistance);
    for (let i = 0; i < 100; i++) c.zoomBy(0.5);
    expect(c.distance).toBe(c.maxDistance);
    c.pan(30, 10);
    c.reset();
    expect(c.distance).toBe(home);
    expect(c.target).toEqual({ x: 0, y: 0, z: 0 });
    expect(c.yaw).toBe(0.6);
  });

  test("auto-rotate advances yaw only while enabled", () => {
    const c = new OrbitCamera(home, 10);
    const y0 = c.yaw;
    c.tick(50);
    expect(c.yaw).toBeGreaterThan(y0);
    expect(c.toggleAutoRotate()).toBe(false);
    const y1 = c.yaw;
    c.tick(50);
    expect(c.yaw).toBe(y1);
  });

  test("pan moves the target within bounds", () => {
    const c = new OrbitCamera(home, 10);
    c.pan(4, 0);
    expect(Math.hypot(c.target.x, c.target.y, c.target.z)).toBeGreaterThan(0);
    for (let i = 0; i < 500; i++) c.pan(40, 20);
    expect(Math.hypot(c.target.x, c.target.y, c.target.z)).toBeLessThanOrEqual(12.0001);
  });
});

describe("projectPoint / pickCell", () => {
  test("the target projects to the center; behind-camera points are dropped", () => {
    const c = new OrbitCamera(fitDistance(10), 10);
    const p = projectPoint(c, c.target, FOV, 2, 120, 40)!;
    expect(p.x).toBe(60);
    expect(Math.abs(p.y - 20)).toBeLessThanOrEqual(1); // float noise may land on the 19/20 cell boundary
    expect(p.depth).toBeCloseTo(c.distance, 6);
    const f = c.forward();
    const behind = { x: -f.x * 1000, y: -f.y * 1000, z: -f.z * 1000 };
    expect(projectPoint(c, behind, FOV, 2, 120, 40)).toBeUndefined();
  });

  test("a point to the right of the view projects right of center", () => {
    const c = new OrbitCamera(fitDistance(10), 10);
    const r = c.right();
    const p = projectPoint(c, { x: r.x * 3, y: r.y * 3, z: r.z * 3 }, FOV, 2, 120, 40)!;
    expect(p.x).toBeGreaterThan(60);
    expect(Math.abs(p.y - 20)).toBeLessThanOrEqual(1); // float noise may land on the 19/20 cell boundary
  });

  test("pickCell finds the nearest node inside tolerance, none outside", () => {
    const pts = [
      { id: "a", x: 10, y: 5, depth: 10 },
      { id: "b", x: 12, y: 5, depth: 10 },
    ];
    expect(pickCell(pts, 10, 5)).toBe("a");
    expect(pickCell(pts, 12, 6)).toBe("b");
    expect(pickCell(pts, 40, 20)).toBeUndefined();
  });
});

describe("labels", () => {
  test("placeLabels never overlaps, stays in bounds and prefers high priority", () => {
    const cands = [
      { id: "a", text: "alpha", x: 10, y: 5, priority: 1 },
      { id: "b", text: "bravo", x: 11, y: 5, priority: 900 },
      { id: "c", text: "clipped-at-the-edge", x: 38, y: 5, priority: 10 },
    ];
    const bounds = { left: 0, right: 40, top: 2, bottom: 20 };
    const placed = placeLabels(cands, bounds);
    expect(placed.find((p) => p.id === "b")).toBeDefined();
    const cells = new Set<string>();
    for (const l of placed) {
      expect(l.x).toBeGreaterThanOrEqual(bounds.left);
      expect(l.x + l.text.length).toBeLessThanOrEqual(bounds.right);
      for (let i = 0; i < l.text.length; i++) {
        const k = `${l.x + i},${l.y}`;
        expect(cells.has(k)).toBe(false);
        cells.add(k);
      }
    }
  });

  test("priority order mirrors 2D: selected > root > neighbor > index > missing > leaf", () => {
    const model = buildSceneModel(graph, pos);
    const sel = model.byId.get("docs/docs-index.md")!;
    const nb = neighborIds(model, sel.id);
    expect(nb.has("docs/guide.md")).toBe(true);
    const prio = (id: string) => labelPriority(model.byId.get(id)!, sel.id, nb, 0);
    expect(prio(sel.id)).toBeGreaterThan(prio("wiki-index.md"));
    expect(prio("wiki-index.md")).toBeGreaterThan(prio("docs/guide.md"));
    expect(prio("docs/guide.md")).toBeGreaterThan(prio("notes/notes-index.md"));
    expect(prio("notes/notes-index.md")).toBeGreaterThan(prio("missing:ghost"));
    expect(prio("missing:ghost")).toBeGreaterThan(prio("notes/todo.md"));
  });
});

describe("2D output is preserved (--print and --2d)", () => {
  const cli = resolve(import.meta.dir, "../src/cli.ts");
  const run = async (...args: string[]) => {
    const proc = Bun.spawn(["bun", "run", cli, repo, ...args, "--width", "100", "--height", "30"], {
      stdout: "pipe",
      stderr: "pipe",
    });
    const [out, err, code] = await Promise.all([new Response(proc.stdout).text(), new Response(proc.stderr).text(), proc.exited]);
    return { out, err, code };
  };

  test("--print and --2d render the same static 2D frame", async () => {
    const print = await run("--print");
    const twoD = await run("--2d");
    expect(print.code).toBe(0);
    expect(twoD.code).toBe(0);
    expect(print.out).toContain("wiki/wiki-index.md");
    expect(print.out).toContain("docs-index");
    expect(print.out.split("\n").length).toBeGreaterThan(10);
    expect(twoD.out).toBe(print.out);
    expect(print.err).toBe("");
  });
});
