"""Full-screen Markdown viewer with incremental, case-insensitive in-document search.

Keys: ``f`` search, ``Enter`` (in search) keep highlights and go back to reading, ``Esc`` clear the
search while the search input is open and otherwise return to the graph, ``j``/``k`` and the usual
scroll keys move.
External links are never opened (no browser is launched); clicking one only shows a notice.
"""

from __future__ import annotations

import os
import re
from typing import Dict, Optional, Set, Tuple

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Input, Markdown, Static

try:  # the block classes are not part of Textual's documented public surface
    from textual.widgets._markdown import MarkdownBlock
except ImportError:  # pragma: no cover - highlighting degrades to "unavailable"
    MarkdownBlock = None  # type: ignore[assignment,misc]

HIGHLIGHT_STYLE = "bold black on #ffd75f"


class _MarkdownHighlighter:
    """Narrow adapter that highlights text inside a rendered ``Markdown`` widget.

    Textual's ``Markdown`` exposes no search/highlight API, so this reads each leaf block's current
    ``Content`` (private ``_content``) once, keeps the pristine copy, and swaps in a highlighted copy
    through the public ``set_content`` (``Content.highlight_regex``). Everything that touches Textual
    internals lives here; if they change, highlighting reports itself unavailable instead of crashing.
    Code fences and table cells that do not expose block content are searched/highlighted only when
    their blocks do.
    """

    def __init__(self, markdown: Markdown) -> None:
        self._markdown = markdown
        self._originals: Dict[Widget, Content] = {}
        self._marked: Set[Widget] = set()

    @property
    def available(self) -> bool:
        return MarkdownBlock is not None

    def _original(self, block: Widget) -> Optional[Content]:
        if block in self._originals:
            return self._originals[block]
        content = getattr(block, "_content", None)
        if not isinstance(content, Content) or not content.plain:
            return None
        self._originals[block] = content
        return content

    def apply(self, query: str) -> Tuple[int, Optional[Widget]]:
        """Highlight every literal, case-insensitive match; ``""`` clears. Returns (count, first block)."""
        if MarkdownBlock is None:
            return 0, None
        pattern = re.compile(re.escape(query), re.IGNORECASE) if query else None
        total = 0
        first: Optional[Widget] = None
        for block in list(self._markdown.query(MarkdownBlock)):
            original = self._original(block)
            if original is None:
                continue
            count = len(pattern.findall(original.plain)) if pattern else 0
            try:
                if count:
                    block.set_content(original.highlight_regex(pattern, style=HIGHLIGHT_STYLE))
                    self._marked.add(block)
                    total += count
                    if first is None:
                        first = block
                elif block in self._marked:
                    block.set_content(original)
                    self._marked.discard(block)
            except Exception:  # a block that refuses the swap must not break the viewer
                self._marked.discard(block)
        return total, first


class MarkdownViewerScreen(Screen):
    """Read-only Markdown document pushed over the graph; ``Esc`` pops back to it."""

    DEFAULT_CSS = """
    MarkdownViewerScreen { layout: vertical; }
    MarkdownViewerScreen #viewer-title { height: 1; padding: 0 1; background: $primary; color: $text; }
    MarkdownViewerScreen #viewer-scroll { height: 1fr; }
    MarkdownViewerScreen #search-input { display: none; }
    MarkdownViewerScreen #search-status { display: none; height: 1; padding: 0 1; color: $text-muted; }
    """
    BINDINGS = [
        Binding("f", "search", "Find", show=False),
        Binding("escape", "back", "Back", show=False),
        Binding("j", "scroll_by(3)", "Down", show=False),
        Binding("k", "scroll_by(-3)", "Up", show=False),
    ]

    def __init__(self, path: str, title: Optional[str] = None) -> None:
        super().__init__()
        self._path = path
        self._title = title or os.path.basename(path)
        self._source = self._read(path)
        self._query = ""
        self._highlighter: Optional[_MarkdownHighlighter] = None

    @staticmethod
    def _read(path: str) -> str:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return "*This file could not be read.*"

    # -- composition -----------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Static(self._title, id="viewer-title", markup=False)
        with VerticalScroll(id="viewer-scroll"):
            yield Markdown(self._source, id="markdown-content", open_links=False)
        yield Input(placeholder="Search - Enter keeps highlights, Esc clears", id="search-input")
        yield Static("", id="search-status", markup=False)

    def on_mount(self) -> None:
        self._highlighter = _MarkdownHighlighter(self.query_one("#markdown-content", Markdown))
        self._focus_document()

    # -- helpers ---------------------------------------------------------
    @property
    def _input(self) -> Input:
        return self.query_one("#search-input", Input)

    @property
    def _status(self) -> Static:
        return self.query_one("#search-status", Static)

    def _focus_document(self) -> None:
        self.query_one("#viewer-scroll", VerticalScroll).focus()

    def _search_active(self) -> bool:
        """True only while the search input is visible; after Enter the next Esc leaves the viewer."""
        return bool(self._input.display)

    def _run_search(self, query: str) -> None:
        self._query = query
        highlighter = self._highlighter
        if highlighter is None:
            return
        total, first = highlighter.apply(query)
        if not highlighter.available:
            text = "Highlighting is unavailable with this Textual version"
        elif not query:
            text = "Type to search"
        elif total:
            text = "%d match%s" % (total, "" if total == 1 else "es")
        else:
            text = "No matches"
        self._status.update(text)
        if first is not None:
            first.scroll_visible(animate=False)

    # -- actions ---------------------------------------------------------
    def action_scroll_by(self, lines: int) -> None:
        self.query_one("#viewer-scroll", VerticalScroll).scroll_relative(y=lines, animate=False)

    def action_search(self) -> None:
        self._input.display = True
        self._status.display = True
        self._input.focus()

    def action_back(self) -> None:
        if self._search_active():
            self._clear_search()
        else:
            self.app.pop_screen()

    def _clear_search(self) -> None:
        self._input.value = ""
        self._run_search("")
        self._input.display = False
        self._status.display = False
        self._focus_document()

    # -- events ----------------------------------------------------------
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "search-input":
            return
        event.stop()
        self._run_search(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "search-input":
            return
        event.stop()
        self._input.display = False  # highlights and the match count stay until Esc
        self._focus_document()

    def on_markdown_link_clicked(self, event: Markdown.LinkClicked) -> None:
        event.stop()
        self.notify("Links are not opened from the viewer", severity="warning", markup=False)
