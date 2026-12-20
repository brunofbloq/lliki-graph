import os
import unittest
from pathlib import Path

from support import WikiCase

from lliki_graph.wiki import (
    extract_links, find_wiki_dir, load_wiki_graph, resolve_link, source_path_for, WikiError,
)


class ExtractLinksTest(unittest.TestCase):
    def test_strips_anchors_and_aliases_ignores_code(self):
        md = "[[a#h|Alias]] [[b]] `[[inline]]`\n```\n[[fenced]]\n```\n[[#only-anchor]]"
        self.assertEqual(extract_links(md), ["a", "b"])


class ResolveLinkTest(WikiCase):
    def setUp(self):
        self.wiki = self.make_wiki(
            {
                "wiki-index.md": "",
                "decisions.md": "",
                "docs/docs-index.md": "",
                "docs/guide.md": "",
                "other/guide.md": "",
            }
        )

    def test_prefers_current_file_relative_then_wiki_relative(self):
        r = lambda frm, t: resolve_link(self.wiki, frm, t)
        self.assertEqual(r("docs/docs-index.md", "guide"), ("docs/guide.md", None))
        self.assertEqual(r("docs/docs-index.md", "decisions"), ("decisions.md", None))
        self.assertEqual(r("docs/docs-index.md", "other/guide"), ("other/guide.md", None))
        self.assertEqual(r("wiki-index.md", "docs/guide"), ("docs/guide.md", None))

    def test_missing_and_outside(self):
        r = lambda frm, t: resolve_link(self.wiki, frm, t)
        self.assertEqual(r("wiki-index.md", "nope"), (None, "missing"))
        self.assertEqual(r("docs/docs-index.md", "../../secret"), (None, "outside"))
        self.assertEqual(r("wiki-index.md", "../wiki-index"), (None, "outside"))
        self.assertEqual(r("wiki-index.md", "C:/Windows/win.ini"), (None, "outside"))

    def test_existing_file_outside_the_wiki_is_never_resolved(self):
        parent = self.make_wiki({"secret.md": "top secret", "wiki/wiki-index.md": "[[../secret]]"})
        wiki = os.path.join(parent, "wiki")
        self.assertEqual(resolve_link(wiki, "wiki-index.md", "../secret"), (None, "outside"))
        g = load_wiki_graph(wiki)
        self.assertEqual([(u.target, u.reason) for u in g.unresolved], [("../secret", "outside")])
        self.assertEqual(len(g.nodes), 2)

    def test_symlink_escaping_the_wiki_is_outside(self):
        parent = self.make_wiki({"secret.md": "x", "wiki/wiki-index.md": "[[leak]]"})
        link = Path(parent, "wiki", "leak.md")
        try:
            link.symlink_to(Path(parent, "secret.md"))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this platform/user")
        self.assertEqual(resolve_link(os.path.join(parent, "wiki"), "wiki-index.md", "leak"), (None, "outside"))


class LoadWikiGraphTest(WikiCase):
    def test_expands_only_index_files_recursively(self):
        wiki = self.make_wiki(
            {
                "wiki-index.md": "[[docs/docs-index]] [[notes]]",
                "docs/docs-index.md": "[[guide]] [[deep/deep-index]]",
                "docs/guide.md": "[[hidden-from-leaf]]",
                "docs/deep/deep-index.md": "[[../guide]] [[leaf2]]",
                "docs/deep/leaf2.md": "",
                "notes.md": "[[hidden-from-leaf]]",
                "hidden-from-leaf.md": "",
            }
        )
        g = load_wiki_graph(wiki)
        self.assertEqual(
            sorted(n.id for n in g.nodes),
            sorted(
                ["wiki-index.md", "docs/docs-index.md", "notes.md", "docs/guide.md",
                 "docs/deep/deep-index.md", "docs/deep/leaf2.md"]
            ),
        )
        kinds = {n.id: n.kind for n in g.nodes}
        self.assertEqual(kinds["wiki-index.md"], "root")
        self.assertEqual(kinds["docs/deep/deep-index.md"], "index")
        self.assertEqual(kinds["docs/guide.md"], "leaf")
        self.assertEqual({n.id: n.depth for n in g.nodes}["docs/deep/deep-index.md"], 2)
        self.assertEqual(g.unresolved, [])

    def test_dedupes_links_and_survives_cycles_and_self_links(self):
        wiki = self.make_wiki(
            {
                "wiki-index.md": "[[a/a-index]] [[a/a-index|again]] [[a/a-index#x]] [[wiki-index]]",
                "a/a-index.md": "[[../wiki-index]] [[b-index]] [[a-index]]",
                "a/b-index.md": "[[a-index]] [[../wiki-index]]",
            }
        )
        g = load_wiki_graph(wiki)
        self.assertEqual(sorted(n.id for n in g.nodes), ["a/a-index.md", "a/b-index.md", "wiki-index.md"])
        self.assertEqual(
            sorted("%s>%s" % (e.from_, e.to) for e in g.edges),
            [
                "a/a-index.md>a/b-index.md",
                "a/a-index.md>wiki-index.md",
                "a/b-index.md>a/a-index.md",
                "a/b-index.md>wiki-index.md",
                "wiki-index.md>a/a-index.md",
            ],
        )

    def test_missing_and_outside_become_unresolved_nodes(self):
        wiki = self.make_wiki(
            {"wiki-index.md": "[[ghost]] [[ghost]] [[../outside]] [[real]]", "real.md": ""}
        )
        g = load_wiki_graph(wiki)
        self.assertEqual(
            [(u.from_, u.target, u.reason) for u in g.unresolved],
            [("wiki-index.md", "ghost", "missing"), ("wiki-index.md", "../outside", "outside")],
        )
        self.assertEqual([n.label for n in g.nodes if n.kind == "missing"], ["ghost", "../outside"])
        self.assertEqual(len(g.edges), 3)

    def test_find_wiki_dir_and_missing_root(self):
        with self.assertRaises(WikiError):
            load_wiki_graph(self.make_wiki({"other.md": ""}))
        repo = self.make_wiki({"wiki/wiki-index.md": ""})
        self.assertEqual(find_wiki_dir(repo), os.path.join(repo, "wiki"))
        self.assertEqual(find_wiki_dir(os.path.join(repo, "wiki")), os.path.join(repo, "wiki"))
        with self.assertRaises(WikiError):
            find_wiki_dir(self.make_wiki({"x.md": ""}))

    def test_to_dict_shape(self):
        d = load_wiki_graph(self.make_wiki({"wiki-index.md": "[[a]]", "a.md": ""})).to_dict()
        self.assertEqual(set(d), {"rootId", "wikiDir", "nodes", "edges", "unresolved"})
        self.assertEqual(d["edges"], [{"from": "wiki-index.md", "to": "a.md"}])
        self.assertEqual(set(d["nodes"][0]), {"id", "label", "kind", "folder", "depth"})


class SourcePathForTest(WikiCase):
    def test_only_existing_real_nodes_resolve_inside_wiki(self):
        wiki = self.make_wiki({"wiki-index.md": "[[leaf]]", "leaf.md": "text"})
        graph = load_wiki_graph(wiki)
        self.assertEqual(source_path_for(graph, "leaf.md"), os.path.join(wiki, "leaf.md"))
        self.assertIsNone(source_path_for(graph, "missing:ghost"))
        self.assertIsNone(source_path_for(graph, "not-a-node.md"))

    def test_rejects_deleted_files_and_escaping_symlinks(self):
        wiki = self.make_wiki({"wiki-index.md": "[[leaf]]", "leaf.md": "text"})
        graph = load_wiki_graph(wiki)
        os.remove(os.path.join(wiki, "leaf.md"))
        self.assertIsNone(source_path_for(graph, "leaf.md"))

        parent = self.make_wiki({"secret.md": "private", "wiki/wiki-index.md": "[[leak]]"})
        wiki = os.path.join(parent, "wiki")
        try:
            os.symlink(os.path.join(parent, "secret.md"), os.path.join(wiki, "leak.md"))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this platform/user")
        graph = load_wiki_graph(wiki)
        self.assertIsNone(source_path_for(graph, "leak.md"))


if __name__ == "__main__":
    unittest.main()
