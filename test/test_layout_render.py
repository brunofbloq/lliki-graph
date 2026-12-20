import math
import unittest
from typing import Dict, Tuple

from support import SAMPLE, WikiCase

from lliki_graph.layout import layout_graph, mulberry32
from lliki_graph.render import Grid, render_frame
from lliki_graph.view import ViewState
from lliki_graph.wiki import find_wiki_dir, load_wiki_graph


def min_node_distance(pos: Dict[str, Tuple[float, float]]) -> float:
    pts = list(pos.values())
    best = math.inf
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            best = min(best, math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]))
    return best


class LayoutRenderTest(WikiCase):
    def setUp(self):
        self.graph = load_wiki_graph(find_wiki_dir(self.make_wiki(SAMPLE)))

    def test_prng_is_deterministic(self):
        a, b = mulberry32(7), mulberry32(7)
        self.assertEqual([a() for _ in range(5)], [b() for _ in range(5)])
        self.assertTrue(all(0 <= v < 1 for v in (mulberry32(1)() for _ in range(3))))

    def test_layout_seeded_finite_non_overlapping(self):
        a = layout_graph(self.graph, seed=7)
        b = layout_graph(self.graph, seed=7)
        self.assertEqual(a, b)
        self.assertNotEqual(a, layout_graph(self.graph, seed=8))
        self.assertTrue(all(math.isfinite(c) for p in a.values() for c in p))
        self.assertEqual(a["wiki-index.md"], (0.0, 0.0))
        self.assertGreater(min_node_distance(a), 0.5)

    def frame(self, mode3d=False, w=120, h=40):
        state = ViewState(self.graph, layout_graph(self.graph), mode3d=mode3d)
        grid = Grid(w, h)
        state.fit(w, h)
        info = render_frame(grid, state)
        return state, grid.to_string(), info

    def test_2d_frame_has_title_root_glyph_and_labels(self):
        _, out, info = self.frame()
        self.assertIn("wiki/wiki-index.md", out)
        self.assertIn("◉", out)  # root glyph
        self.assertIn("docs-index", out)
        self.assertIn("7 nodes · 6 edges · 3 indexes · 1 unresolved", out)
        self.assertGreater(info[0], 4)
        self.assertIn("[2D]", out)

    def test_3d_frame_renders_and_rotation_changes_it(self):
        state, out, info = self.frame(mode3d=True)
        self.assertIn("[3D", out)
        self.assertIn("docs-index", out)
        self.assertGreater(info[0], 4)
        before = state.to_screen("docs/guide.md", 120, 40)
        state.rotate(0.5, 0.0)
        self.assertNotEqual(before, state.to_screen("docs/guide.md", 120, 40))
        state.set_3d(False, 120, 40)
        self.assertEqual(state.to_screen("docs/guide.md", 120, 40)[2], 0.0)

    def test_select_wraps_and_pick_finds_node(self):
        for mode3d in (False, True):
            state = ViewState(self.graph, layout_graph(self.graph), mode3d=mode3d)
            state.fit(120, 40)
            state.select(-1, 120, 40)
            self.assertEqual(state.selected, len(self.graph.nodes) - 1)
            x, y, _ = state.to_screen("wiki-index.md", 120, 40)
            self.assertEqual(state.pick(x, y, 120, 40), "wiki-index.md")

    def test_to_rich_matches_plain_text(self):
        state = ViewState(self.graph, layout_graph(self.graph))
        grid = Grid(100, 30)
        state.fit(100, 30)
        render_frame(grid, state)
        rich = grid.to_rich()
        self.assertEqual(rich.plain.split("\n")[0].rstrip(), grid.to_string().split("\n")[0])
        self.assertEqual(len(rich.plain.split("\n")), 30)


if __name__ == "__main__":
    unittest.main()
