"""Pilot coverage for opening Markdown from the graph and searching in the viewer."""

import unittest

from support import WikiCase

from lliki_graph.app import GraphView, WikiGraphApp
from lliki_graph.layout import layout_graph
from lliki_graph.view import ViewState
from lliki_graph.viewer import MarkdownBlock, MarkdownViewerScreen
from lliki_graph.wiki import find_wiki_dir, load_wiki_graph

SIZE = (120, 40)


class MarkdownViewerTest(unittest.IsolatedAsyncioTestCase):
    def app(self, content=""):
        helper = WikiCase()
        helper.setUp()
        helper.addCleanup(helper.doCleanups)
        self.addCleanup(helper.doCleanups)
        root = helper.make_wiki(
            {
                "wiki/wiki-index.md": "[[docs/docs-index]]",
                "wiki/docs/docs-index.md": content,
            }
        )
        graph = load_wiki_graph(find_wiki_dir(root))
        state = ViewState(graph, layout_graph(graph), mode3d=False)
        return WikiGraphApp(state)

    async def test_keyboard_opens_selected_file_and_escape_returns_to_graph(self):
        app = self.app("# Heading\ncontent")
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            app.state.select_id("docs/docs-index.md", *SIZE)
            await pilot.press("o")
            await pilot.pause()
            self.assertIsInstance(app.screen, MarkdownViewerScreen)
            viewer = app.screen
            self.assertEqual(viewer._source, "# Heading\ncontent")

            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(len(app.screen_stack), 1)
            self.assertIsNotNone(app.screen.query_one(GraphView))
            self.assertEqual(app.state.selected_node.id, "docs/docs-index.md")

    async def test_second_click_on_selected_file_opens_viewer(self):
        app = self.app("Markdown")
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            x, y, _ = app.state.to_screen("docs/docs-index.md", *SIZE)
            await pilot.click(GraphView, offset=(x, y))
            self.assertEqual(len(app.screen_stack), 1)
            await pilot.click(GraphView, offset=(x, y))
            await pilot.pause()
            self.assertIsInstance(app.screen, MarkdownViewerScreen)

    async def test_live_search_is_literal_case_insensitive_and_escape_is_staged(self):
        app = self.app("Cat. scatter cat. CATx")
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            app.state.select_id("docs/docs-index.md", *SIZE)
            await pilot.press("o")
            await pilot.pause()
            viewer = app.screen
            content = viewer.query_one("#markdown-content")

            await pilot.press("f")
            search_input = viewer.query_one("#search-input")
            self.assertEqual(app.focused, search_input)
            search_input.value = "cat."
            await pilot.pause()
            self.assertEqual(search_input.value, "cat.")
            self.assertIn("2", viewer.query_one("#search-status").render().plain)
            blocks = list(content.query(MarkdownBlock))
            self.assertTrue(blocks)
            rendered = blocks[0]._content
            highlighted = [
                rendered.plain[span.start:span.end].lower()
                for span in rendered.spans
                if rendered.plain[span.start:span.end].lower() == "cat."
            ]
            self.assertEqual(len(highlighted), 2)

            await pilot.press("enter")
            await pilot.pause()
            self.assertTrue(any("Cat. scatter cat. CATx" in block._content.plain for block in blocks))
            self.assertEqual(app.focused, viewer.query_one("#viewer-scroll"))
            self.assertIs(app.screen, viewer)

            await pilot.press("f")
            search_input.value = "scatter"
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(search_input.value, "")
            self.assertIs(app.screen, viewer)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(len(app.screen_stack), 1)
            self.assertIsNotNone(app.screen.query_one(GraphView))
            self.assertEqual(app.state.selected_node.id, "docs/docs-index.md")


if __name__ == "__main__":
    unittest.main()
