import { describe, expect, test } from "bun:test";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { layoutGraph, minNodeDistance } from "../src/layout.ts";
import { TextSink, renderFrame } from "../src/render.ts";
import { ViewState } from "../src/view.ts";
import { findWikiDir, loadWikiGraph } from "../src/wiki.ts";

const lliki = resolve(import.meta.dir, "../../lliki");
const demo = existsSync(resolve(lliki, "wiki/wiki-index.md")) ? describe : describe.skip;

demo("lliki demo graph", () => {
  const graph = loadWikiGraph(findWikiDir(lliki));

  test("discovers the expected index tree", () => {
    const indexes = graph.nodes.filter((n) => n.kind === "index" || n.kind === "root").map((n) => n.id).sort();
    expect(indexes).toEqual([
      "docs/docs-index.md",
      "exploratory/exploratory-index.md",
      "notes/notes-index.md",
      "tasks/tasks-index.md",
      "wiki-index.md",
    ]);
    expect(graph.rootId).toBe("wiki-index.md");
    expect(graph.unresolved).toEqual([]);
  });

  test("layout is seeded, finite and non-overlapping", () => {
    const a = layoutGraph(graph, { seed: 7 });
    const b = layoutGraph(graph, { seed: 7 });
    expect([...a]).toEqual([...b]);
    for (const p of a.values()) {
      expect(Number.isFinite(p.x)).toBe(true);
      expect(Number.isFinite(p.y)).toBe(true);
    }
    expect(a.get("wiki-index.md")).toEqual({ x: 0, y: 0 });
    expect(minNodeDistance(a)).toBeGreaterThan(0.5);
  });

  test("frame renders title, root glyph and prioritized labels", () => {
    const state = new ViewState(graph, layoutGraph(graph));
    const sink = new TextSink(120, 40);
    state.fit(120, 40);
    const info = renderFrame(sink, state);
    const out = sink.toString();
    expect(out).toContain("wiki/wiki-index.md");
    expect(out).toContain("◉");
    expect(out).toContain("docs-index");
    expect(info.labelsDrawn).toBeGreaterThan(5);
  });
});

describe("ViewState", () => {
  test("select wraps and pick finds a node under the cursor", () => {
    const graph = loadWikiGraph(findWikiDir(lliki));
    const state = new ViewState(graph, layoutGraph(graph));
    state.fit(120, 40);
    state.select(-1, 120, 40);
    expect(state.selected).toBe(graph.nodes.length - 1);
    const p = state.toScreen("wiki-index.md", 120, 40)!;
    expect(state.pick(p.x, p.y, 120, 40)).toBe("wiki-index.md");
  });
});
