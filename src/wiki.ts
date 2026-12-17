import { existsSync, readFileSync, statSync } from "node:fs";
import { join, posix } from "node:path";

export type NodeKind = "root" | "index" | "leaf" | "missing";

export interface WikiNode {
  /** Wiki-relative posix path (e.g. `docs/docs-index.md`); `missing:<target>` for unresolved. */
  id: string;
  /** Short display label (file stem, or the raw target for unresolved links). */
  label: string;
  kind: NodeKind;
  /** First path segment ("" for files directly under wiki/). */
  folder: string;
  /** Tree depth from the root index (BFS). */
  depth: number;
}

export interface WikiEdge {
  from: string;
  to: string;
}

export interface Unresolved {
  from: string;
  target: string;
  reason: "missing" | "outside";
}

export interface WikiGraph {
  rootId: string;
  wikiDir: string;
  nodes: WikiNode[];
  edges: WikiEdge[];
  unresolved: Unresolved[];
}

export const ROOT_ID = "wiki-index.md";

export const isIndexFile = (id: string): boolean => posix.basename(id).endsWith("-index.md");

/** Extract Obsidian `[[target#anchor|alias]]` targets (anchor/alias stripped), ignoring code. */
export function extractLinks(markdown: string): string[] {
  const stripped = markdown
    .replace(/```[\s\S]*?```|~~~[\s\S]*?~~~/g, "")
    .replace(/`[^`\n]*`/g, "");
  const out: string[] = [];
  for (const m of stripped.matchAll(/!?\[\[([^\[\]\n]+?)\]\]/g)) {
    let t = m[1] ?? "";
    const pipe = t.indexOf("|");
    if (pipe >= 0) t = t.slice(0, pipe);
    const hash = t.indexOf("#");
    if (hash >= 0) t = t.slice(0, hash);
    t = t.replace(/\\$/, "").trim();
    if (t) out.push(t);
  }
  return out;
}

function isFile(path: string): boolean {
  try {
    return existsSync(path) && statSync(path).isFile();
  } catch {
    return false;
  }
}

export type Resolution = { id: string } | { reason: "missing" | "outside" };

/**
 * Resolve a link target found in `fromId`. Current-file-relative is tried first, then
 * wiki-relative. Anything that normalizes outside the wiki directory is rejected.
 */
export function resolveLink(wikiDir: string, fromId: string, rawTarget: string): Resolution {
  const t = rawTarget.replace(/\\/g, "/").trim();
  const names = t.toLowerCase().endsWith(".md") ? [t] : [`${t}.md`];
  if (posix.extname(t) && !t.toLowerCase().endsWith(".md")) names.push(t);
  const bases = t.startsWith("/") ? [""] : [posix.dirname(fromId), ""];
  let outside = false;
  for (const base of bases) {
    for (const name of names) {
      const n = posix.normalize(posix.join(base, name.replace(/^\/+/, "")));
      if (n === ".." || n.startsWith("../") || posix.isAbsolute(n) || /^[a-zA-Z]:/.test(n)) {
        outside = true;
        continue;
      }
      if (isFile(join(wikiDir, n))) return { id: n };
    }
  }
  return { reason: outside ? "outside" : "missing" };
}

const folderOf = (id: string): string => {
  const i = id.indexOf("/");
  return i < 0 ? "" : id.slice(0, i);
};

const labelOf = (id: string): string => posix.basename(id).replace(/\.md$/i, "");

/**
 * Discover the index tree starting at `<wikiDir>/wiki-index.md`. Only `*-index.md`
 * files (and the root) are read and expanded; other documents are leaves.
 */
export function loadWikiGraph(wikiDir: string): WikiGraph {
  const rootPath = join(wikiDir, ROOT_ID);
  if (!isFile(rootPath)) throw new Error(`Root index not found: ${rootPath}`);

  const nodes = new Map<string, WikiNode>();
  const edgeKeys = new Set<string>();
  const edges: WikiEdge[] = [];
  const unresolved: Unresolved[] = [];
  const unresolvedKeys = new Set<string>();
  const queue: string[] = [ROOT_ID];

  nodes.set(ROOT_ID, { id: ROOT_ID, label: labelOf(ROOT_ID), kind: "root", folder: "", depth: 0 });

  const addEdge = (from: string, to: string) => {
    if (from === to) return;
    const key = `${from}\0${to}`;
    if (edgeKeys.has(key)) return;
    edgeKeys.add(key);
    edges.push({ from, to });
  };

  for (let qi = 0; qi < queue.length; qi++) {
    const fromId = queue[qi]!;
    const from = nodes.get(fromId)!;
    let text: string;
    try {
      text = readFileSync(join(wikiDir, fromId), "utf8");
    } catch {
      continue;
    }
    for (const target of extractLinks(text)) {
      const res = resolveLink(wikiDir, fromId, target);
      if ("reason" in res) {
        const mid = `missing:${target}`;
        if (!nodes.has(mid)) {
          nodes.set(mid, { id: mid, label: target, kind: "missing", folder: "", depth: from.depth + 1 });
        }
        addEdge(fromId, mid);
        const uk = `${fromId}\0${target}`;
        if (!unresolvedKeys.has(uk)) {
          unresolvedKeys.add(uk);
          unresolved.push({ from: fromId, target, reason: res.reason });
        }
        continue;
      }
      const id = res.id;
      if (!nodes.has(id)) {
        const index = isIndexFile(id);
        nodes.set(id, {
          id,
          label: labelOf(id),
          kind: index ? "index" : "leaf",
          folder: folderOf(id),
          depth: from.depth + 1,
        });
        if (index) queue.push(id);
      }
      addEdge(fromId, id);
    }
  }

  return { rootId: ROOT_ID, wikiDir, nodes: [...nodes.values()], edges, unresolved };
}

/** Accept a repository root (containing `wiki/`) or the wiki directory itself. */
export function findWikiDir(path: string): string {
  const inRepo = join(path, "wiki");
  if (isFile(join(inRepo, ROOT_ID))) return inRepo;
  if (isFile(join(path, ROOT_ID))) return path;
  throw new Error(`No wiki/${ROOT_ID} found under ${path}`);
}
