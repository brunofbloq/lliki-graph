import { afterAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { extractLinks, findWikiDir, loadWikiGraph, resolveLink } from "../src/wiki.ts";

const made: string[] = [];
function makeWiki(files: Record<string, string>): string {
  const dir = mkdtempSync(join(tmpdir(), "wiki-graph-"));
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

describe("extractLinks", () => {
  test("strips anchors and aliases, ignores code", () => {
    const md = "[[a#h|Alias]] [[b]] `[[inline]]`\n```\n[[fenced]]\n```\n[[#only-anchor]]";
    expect(extractLinks(md)).toEqual(["a", "b"]);
  });
});

describe("resolveLink", () => {
  const wiki = makeWiki({
    "wiki-index.md": "",
    "decisions.md": "",
    "docs/docs-index.md": "",
    "docs/guide.md": "",
    "other/guide.md": "",
  });
  test("prefers current-file-relative, then wiki-relative", () => {
    expect(resolveLink(wiki, "docs/docs-index.md", "guide")).toEqual({ id: "docs/guide.md" });
    expect(resolveLink(wiki, "docs/docs-index.md", "decisions")).toEqual({ id: "decisions.md" });
    expect(resolveLink(wiki, "docs/docs-index.md", "other/guide")).toEqual({ id: "other/guide.md" });
    expect(resolveLink(wiki, "wiki-index.md", "docs/guide")).toEqual({ id: "docs/guide.md" });
  });
  test("reports missing and out-of-wiki targets", () => {
    expect(resolveLink(wiki, "wiki-index.md", "nope")).toEqual({ reason: "missing" });
    expect(resolveLink(wiki, "docs/docs-index.md", "../../secret")).toEqual({ reason: "outside" });
    expect(resolveLink(wiki, "wiki-index.md", "../wiki-index")).toEqual({ reason: "outside" });
  });
});

describe("loadWikiGraph", () => {
  test("expands only *-index.md files, recursively; leaves are not read", () => {
    const wiki = makeWiki({
      "wiki-index.md": "[[docs/docs-index]] [[notes]]",
      "docs/docs-index.md": "[[guide]] [[deep/deep-index]]",
      "docs/guide.md": "[[hidden-from-leaf]]",
      "docs/deep/deep-index.md": "[[../guide]] [[leaf2]]",
      "docs/deep/leaf2.md": "",
      "notes.md": "[[hidden-from-leaf]]",
      "hidden-from-leaf.md": "",
    });
    const g = loadWikiGraph(wiki);
    const ids = g.nodes.map((n) => n.id).sort();
    expect(ids).toEqual(
      ["wiki-index.md", "docs/docs-index.md", "notes.md", "docs/guide.md", "docs/deep/deep-index.md", "docs/deep/leaf2.md"].sort(),
    );
    expect(g.nodes.find((n) => n.id === "wiki-index.md")?.kind).toBe("root");
    expect(g.nodes.find((n) => n.id === "docs/deep/deep-index.md")?.kind).toBe("index");
    expect(g.nodes.find((n) => n.id === "docs/deep/deep-index.md")?.depth).toBe(2);
    expect(g.nodes.find((n) => n.id === "docs/guide.md")?.kind).toBe("leaf");
    expect(g.unresolved).toEqual([]);
  });

  test("dedupes duplicate links and survives cycles / self links", () => {
    const wiki = makeWiki({
      "wiki-index.md": "[[a/a-index]] [[a/a-index|again]] [[a/a-index#x]] [[wiki-index]]",
      "a/a-index.md": "[[../wiki-index]] [[b-index]] [[a-index]]",
      "a/b-index.md": "[[a-index]] [[../wiki-index]]",
    });
    const g = loadWikiGraph(wiki);
    expect(g.nodes.map((n) => n.id).sort()).toEqual(["a/a-index.md", "a/b-index.md", "wiki-index.md"]);
    const keys = g.edges.map((e) => `${e.from}>${e.to}`).sort();
    expect(keys).toEqual([
      "a/a-index.md>a/b-index.md",
      "a/a-index.md>wiki-index.md",
      "a/b-index.md>a/a-index.md",
      "a/b-index.md>wiki-index.md",
      "wiki-index.md>a/a-index.md",
    ]);
  });

  test("surfaces missing and out-of-wiki links as unresolved nodes", () => {
    const wiki = makeWiki({
      "wiki-index.md": "[[ghost]] [[ghost]] [[../outside]] [[real]]",
      "real.md": "",
    });
    const g = loadWikiGraph(wiki);
    expect(g.unresolved).toEqual([
      { from: "wiki-index.md", target: "ghost", reason: "missing" },
      { from: "wiki-index.md", target: "../outside", reason: "outside" },
    ]);
    expect(g.nodes.filter((n) => n.kind === "missing").map((n) => n.label)).toEqual(["ghost", "../outside"]);
    expect(g.edges.length).toBe(3);
  });

  test("throws when the root index is absent; findWikiDir accepts repo or wiki dir", () => {
    const empty = makeWiki({ "other.md": "" });
    expect(() => loadWikiGraph(empty)).toThrow(/Root index not found/);
    const repo = makeWiki({ "wiki/wiki-index.md": "" });
    expect(findWikiDir(repo)).toBe(join(repo, "wiki"));
    expect(findWikiDir(join(repo, "wiki"))).toBe(join(repo, "wiki"));
  });
});
