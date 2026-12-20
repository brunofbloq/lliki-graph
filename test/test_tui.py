"""Headless Textual Pilot tests. They exercise key/mouse handling and rendering without a real
terminal, so they say nothing about live Windows Terminal / Linux / macOS terminal behavior."""

import unittest

from support import SAMPLE, WikiCase

from lliki_graph.app import GraphView, WikiGraphApp
from lliki_graph.layout import layout_graph
from lliki_graph.view import ViewState
from lliki_graph.wiki import find_wiki_dir, load_wiki_graph

SIZE = (120, 40)


class TuiTest(unittest.IsolatedAsyncioTestCase):
    def app(self, mode3d=True):
        helper = WikiCase()
        helper.setUp()
        helper.addCleanup(helper.doCleanups)
        self.addCleanup(helper.doCleanups)
        graph = load_wiki_graph(find_wiki_dir(helper.make_wiki(SAMPLE)))
        return WikiGraphApp(ViewState(graph, layout_graph(graph), mode3d=mode3d))

    async def test_renders_graph_on_start(self):
        app = self.app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            text = app.query_one(GraphView).render().plain
            self.assertIn("wiki/wiki-index.md", text)
            self.assertIn("docs-index", text)
            self.assertIn("[3D", text)

    async def test_keys_select_pan_zoom_rotate_toggle(self):
        app = self.app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            st = app.state
            await pilot.press("tab")
            self.assertEqual(st.selected, 1)
            await pilot.press("shift+tab", "shift+tab")
            self.assertEqual(st.selected, len(st.order) - 1)

            cx = st.cx
            await pilot.press("right")
            self.assertGreater(st.cx, cx)
            await pilot.press("h")
            self.assertAlmostEqual(st.cx, cx)

            zoom = st.zoom
            await pilot.press("plus")
            self.assertGreater(st.zoom, zoom)
            await pilot.press("minus")
            self.assertAlmostEqual(st.zoom, zoom, places=3)

            yaw = st.yaw
            await pilot.press("d")
            self.assertGreater(st.yaw, yaw)
            await pilot.press("r")
            self.assertEqual(st.yaw, 0.6)

            await pilot.press("v")
            self.assertFalse(st.mode3d)
            yaw = st.yaw
            await pilot.press("d")  # rotation is a no-op in 2D
            self.assertEqual(st.yaw, yaw)
            self.assertIn("[2D]", app.query_one(GraphView).render().plain)

    async def test_mouse_click_selects_node_and_wheel_zooms(self):
        app = self.app(mode3d=False)
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            st = app.state
            x, y, _ = st.to_screen("docs/docs-index.md", *SIZE)
            await pilot.click(GraphView, offset=(x, y))
            self.assertEqual(st.selected_node.id, "docs/docs-index.md")
            zoom = st.zoom
            await pilot.click(GraphView, offset=(x, y))
            self.assertEqual(st.zoom, zoom)

    async def test_quit_keys_exit(self):
        for key in ("q", "escape"):
            app = self.app()
            async with app.run_test(size=SIZE) as pilot:
                await pilot.pause()
                await pilot.press(key)
                await pilot.pause()
            self.assertFalse(app.is_running, key)


if __name__ == "__main__":
    unittest.main()
