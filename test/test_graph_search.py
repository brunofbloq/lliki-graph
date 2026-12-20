"""Headless coverage for graph search and its keyboard modal."""

import unittest

from support import SAMPLE, WikiCase

from lliki_graph.app import GraphView, WikiGraphApp
from lliki_graph.layout import layout_graph
from lliki_graph.view import ViewState, search_nodes
from lliki_graph.wiki import WikiNode, find_wiki_dir, load_wiki_graph

SIZE = (120, 40)


class GraphSearchTest(unittest.IsolatedAsyncioTestCase):
    def app(self):
        helper = WikiCase()
        helper.setUp()
        helper.addCleanup(helper.doCleanups)
        self.addCleanup(helper.doCleanups)
        graph = load_wiki_graph(find_wiki_dir(helper.make_wiki(SAMPLE)))
        return WikiGraphApp(ViewState(graph, layout_graph(graph), mode3d=True))

    def test_search_ranks_exact_prefix_label_then_path_stably(self):
        nodes = [
            WikiNode("needle/path.md", "Other", "leaf", "needle", 1),
            WikiNode("substring.md", "A needle here", "leaf", "", 1),
            WikiNode("prefix.md", "Needlework", "leaf", "", 1),
            WikiNode("exact-1.md", "Needle", "leaf", "", 1),
            WikiNode("exact-2.md", "needle", "index", "", 1),
            WikiNode("missing:needle", "Needle", "missing", "", 1),
        ]

        results = search_nodes(nodes, "needle")

        self.assertEqual(
            [node.id for node in results],
            [
                "exact-1.md",
                "exact-2.md",
                "prefix.md",
                "substring.md",
                "needle/path.md",
            ],
        )
        self.assertEqual(
            [node.id for node in search_nodes(nodes, "NEEDLE")],
            [node.id for node in results],
        )
        self.assertTrue(all(node.kind != "missing" for node in results))

    async def test_modal_live_search_cycles_and_enter_commits(self):
        app = self.app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press("f")
            await pilot.pause()
            screen = app.screen
            search_input = screen.query_one("#graph-search-input")
            self.assertEqual(search_input.value, "")
            self.assertEqual(app.focused, search_input)

            search_input.value = "docs"
            await pilot.pause()
            status = screen.query_one("#graph-search-status").render().plain
            self.assertIn("3", status)
            self.assertEqual(app.state.selected_node.id, "docs/docs-index.md")

            await pilot.press("tab")
            self.assertEqual(app.state.selected_node.id, "docs/faq.md")
            await pilot.press("shift+tab")
            self.assertEqual(app.state.selected_node.id, "docs/docs-index.md")

            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(len(app.screen_stack), 1)
            self.assertEqual(app.state.selected_node.id, "docs/docs-index.md")
            self.assertEqual(app.focused, app.screen.query_one(GraphView))

    async def test_escape_restores_selection_and_camera(self):
        app = self.app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            state = app.state
            state.select_id("notes/todo.md", *SIZE)
            state.pan(3, -2)
            state.zoom_by(1.7)
            state.rotate(0.2, -0.1)
            before = (
                state.selected,
                state.cx,
                state.cy,
                state.zoom,
                state.yaw,
                state.pitch,
                state.mode3d,
            )
            await pilot.press("f")
            await pilot.pause()
            search_input = app.screen.query_one("#graph-search-input")
            screen = app.screen
            search_input.value = "docs"
            await pilot.pause()
            self.assertNotEqual(state.selected, before[0])

            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(len(app.screen_stack), 1)
            self.assertEqual(
                (
                    state.selected,
                    state.cx,
                    state.cy,
                    state.zoom,
                    state.yaw,
                    state.pitch,
                    state.mode3d,
                ),
                before,
            )

    async def test_no_matches_and_search_input_does_not_trigger_graph_shortcuts(self):
        app = self.app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            state = app.state
            initial_zoom = state.zoom
            await pilot.press("f")
            await pilot.pause()
            search_input = app.screen.query_one("#graph-search-input")
            screen = app.screen
            search_input.value = "foq0"
            await pilot.pause()
            self.assertEqual(search_input.value, "foq0")
            self.assertIn("no match", app.screen.query_one("#graph-search-status").render().plain.lower())
            self.assertTrue(state.mode3d)
            self.assertEqual(state.yaw, 0.6)
            self.assertEqual(state.zoom, initial_zoom)
            self.assertIs(app.screen, screen)

    async def test_zero_fits_and_f_no_longer_fits(self):
        app = self.app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            state = app.state
            state.pan(5, 3)
            before = (state.cx, state.cy, state.zoom)
            await pilot.press("f")
            await pilot.pause()
            self.assertEqual((state.cx, state.cy, state.zoom), before)
            await pilot.press("escape")
            await pilot.press("0")
            self.assertNotEqual((state.cx, state.cy), before[:2])


if __name__ == "__main__":
    unittest.main()
