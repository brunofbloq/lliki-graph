"""Discover the wiki index tree starting at `<wiki>/wiki-index.md`.

Only `*-index.md` files (and the root) are read and expanded; every other document is a leaf.
Link targets are resolved inside the wiki directory only: anything that normalizes (or, via
symlinks, really resolves) outside it is reported as `outside` and never read.
"""

from __future__ import annotations

import os
import posixpath
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

ROOT_ID = "wiki-index.md"

_FENCED = re.compile(r"```[\s\S]*?```|~~~[\s\S]*?~~~")
_INLINE = re.compile(r"`[^`\n]*`")
_LINK = re.compile(r"!?\[\[([^\[\]\n]+?)\]\]")
_DRIVE = re.compile(r"^[a-zA-Z]:")


class WikiError(Exception):
    """The wiki root could not be found."""


@dataclass
class WikiNode:
    #: Wiki-relative posix path (`docs/docs-index.md`); `missing:<target>` for unresolved links.
    id: str
    label: str
    kind: str  # "root" | "index" | "leaf" | "missing"
    folder: str  # first path segment, "" for files directly under wiki/
    depth: int  # BFS depth from the root index


@dataclass
class WikiEdge:
    from_: str
    to: str


@dataclass
class Unresolved:
    from_: str
    target: str
    reason: str  # "missing" | "outside"


@dataclass
class WikiGraph:
    root_id: str
    wiki_dir: str
    nodes: List[WikiNode] = field(default_factory=list)
    edges: List[WikiEdge] = field(default_factory=list)
    unresolved: List[Unresolved] = field(default_factory=list)

    def to_dict(self) -> dict:
        """JSON-ready dict emitted by the CLI's ``--json`` option."""
        return {
            "rootId": self.root_id,
            "wikiDir": self.wiki_dir,
            "nodes": [
                {"id": n.id, "label": n.label, "kind": n.kind, "folder": n.folder, "depth": n.depth}
                for n in self.nodes
            ],
            "edges": [{"from": e.from_, "to": e.to} for e in self.edges],
            "unresolved": [
                {"from": u.from_, "target": u.target, "reason": u.reason} for u in self.unresolved
            ],
        }


def is_index_file(node_id: str) -> bool:
    return posixpath.basename(node_id).endswith("-index.md")


def extract_links(markdown: str) -> List[str]:
    """Obsidian `[[target#anchor|alias]]` targets (anchor/alias stripped), ignoring code."""
    stripped = _INLINE.sub("", _FENCED.sub("", markdown))
    out = []
    for m in _LINK.finditer(stripped):
        t = m.group(1)
        pipe = t.find("|")
        if pipe >= 0:
            t = t[:pipe]
        hashpos = t.find("#")
        if hashpos >= 0:
            t = t[:hashpos]
        if t.endswith("\\"):
            t = t[:-1]
        t = t.strip()
        if t:
            out.append(t)
    return out


def _real_inside(wiki_dir: str, path: str) -> bool:
    """True when `path` really resolves (symlinks included) to somewhere inside `wiki_dir`."""
    root = os.path.normcase(os.path.realpath(wiki_dir))
    real = os.path.normcase(os.path.realpath(path))
    try:
        return os.path.commonpath([root, real]) == root
    except ValueError:  # different drives
        return False


def _file_state(wiki_dir: str, rel_id: str) -> str:
    """"file" (a regular file inside the wiki), "escapes" (a symlink leaving it) or "none"."""
    path = os.path.join(wiki_dir, *rel_id.split("/"))
    try:
        if not os.path.isfile(path):
            return "none"
    except OSError:
        return "none"
    return "file" if _real_inside(wiki_dir, path) else "escapes"


def resolve_link(wiki_dir: str, from_id: str, raw_target: str) -> Tuple[Optional[str], Optional[str]]:
    """Resolve a link found in `from_id` to `(id, None)` or `(None, "missing" | "outside")`.

    Current-file-relative is tried first, then wiki-relative.
    """
    t = raw_target.replace("\\", "/").strip()
    names = [t] if t.lower().endswith(".md") else [t + ".md"]
    if posixpath.splitext(t)[1] and not t.lower().endswith(".md"):
        names.append(t)
    bases = [""] if t.startswith("/") else [posixpath.dirname(from_id), ""]
    outside = False
    for base in bases:
        for name in names:
            n = posixpath.normpath(posixpath.join(base, name.lstrip("/")))
            if n == ".." or n.startswith("../") or posixpath.isabs(n) or _DRIVE.match(n):
                outside = True
                continue
            state = _file_state(wiki_dir, n)
            if state == "file":
                return n, None
            if state == "escapes":
                outside = True
    return None, "outside" if outside else "missing"


def _folder_of(node_id: str) -> str:
    i = node_id.find("/")
    return "" if i < 0 else node_id[:i]


def _label_of(node_id: str) -> str:
    return re.sub(r"\.md$", "", posixpath.basename(node_id), flags=re.IGNORECASE)


def load_wiki_graph(wiki_dir: str) -> WikiGraph:
    """Breadth-first discovery of the index tree; cycles and duplicate links are collapsed."""
    if _file_state(wiki_dir, ROOT_ID) != "file":
        raise WikiError("Root index not found: " + os.path.join(wiki_dir, ROOT_ID))

    nodes: Dict[str, WikiNode] = {
        ROOT_ID: WikiNode(ROOT_ID, _label_of(ROOT_ID), "root", "", 0)
    }
    edges: List[WikiEdge] = []
    edge_keys = set()
    unresolved: List[Unresolved] = []
    unresolved_keys = set()
    queue = [ROOT_ID]

    def add_edge(a: str, b: str) -> None:
        if a == b or (a, b) in edge_keys:
            return
        edge_keys.add((a, b))
        edges.append(WikiEdge(a, b))

    qi = 0
    while qi < len(queue):
        from_id = queue[qi]
        qi += 1
        origin = nodes[from_id]
        try:
            with open(os.path.join(wiki_dir, *from_id.split("/")), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for target in extract_links(text):
            res_id, reason = resolve_link(wiki_dir, from_id, target)
            if res_id is None:
                mid = "missing:" + target
                if mid not in nodes:
                    nodes[mid] = WikiNode(mid, target, "missing", "", origin.depth + 1)
                add_edge(from_id, mid)
                if (from_id, target) not in unresolved_keys:
                    unresolved_keys.add((from_id, target))
                    unresolved.append(Unresolved(from_id, target, reason or "missing"))
                continue
            if res_id not in nodes:
                index = is_index_file(res_id)
                nodes[res_id] = WikiNode(
                    res_id, _label_of(res_id), "index" if index else "leaf", _folder_of(res_id), origin.depth + 1
                )
                if index:
                    queue.append(res_id)
            add_edge(from_id, res_id)

    return WikiGraph(ROOT_ID, wiki_dir, list(nodes.values()), edges, unresolved)


def source_path_for(graph: WikiGraph, node_id: str) -> Optional[str]:
    """Filesystem path of a real node's markdown file, or `None` when it must not be opened.

    Re-checks everything at call time (the file may have been deleted or replaced by a symlink since
    discovery): the node must exist in `graph` and be a root/index/leaf, its id must be a clean
    wiki-relative posix path, and the file must be a regular file that really resolves inside the wiki.
    """
    node = next((n for n in graph.nodes if n.id == node_id), None)
    if node is None or node.kind not in ("root", "index", "leaf"):
        return None
    if "\\" in node_id or node_id.startswith("/") or _DRIVE.match(node_id):
        return None
    if posixpath.normpath(node_id) != node_id or node_id == ".." or node_id.startswith("../"):
        return None
    path = os.path.join(graph.wiki_dir, *node_id.split("/"))
    try:
        if not os.path.isfile(path) or not _real_inside(graph.wiki_dir, path):
            return None
    except (OSError, ValueError):
        return None
    return path


def find_wiki_dir(path: str) -> str:
    """Accept a repository root (containing `wiki/`) or the wiki directory itself."""
    in_repo = os.path.join(path, "wiki")
    if _file_state(in_repo, ROOT_ID) == "file":
        return in_repo
    if _file_state(path, ROOT_ID) == "file":
        return path
    raise WikiError("No wiki/%s found under %s" % (ROOT_ID, path))
