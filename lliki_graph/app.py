"""Interactive full-screen terminal UI (Textual)."""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Input, Static

from .render import THEME, Grid, render_frame
from .view import ViewState, search_nodes
from .viewer import MarkdownViewerScreen
from .wiki import source_path_for

_SNAPSHOT_FIELDS = ("selected", "cx", "cy", "zoom", "yaw", "pitch", "mode3d")


class GraphSearchScreen(ModalScreen):
    """Bottom-docked live search over graph nodes; the graph underneath keeps its size."""

    DEFAULT_CSS = """
    GraphSearchScreen { align: center bottom; background: transparent; }
    GraphSearchScreen #graph-search-box { width: 100%; height: auto; dock: bottom; }
    GraphSearchScreen #graph-search-status { height: 1; padding: 0 1; }
    """
    BINDINGS = [
        Binding("tab", "cycle(1)", "Next", show=False, priority=True),
        Binding("shift+tab", "cycle(-1)", "Previous", show=False, priority=True),
        Binding("escape", "cancel", "Cancel", show=False, priority=True),
    ]

    def __init__(self, state: ViewState, size, on_change=None):
        super().__init__()
        self.state = state
        self._w, self._h = size
        self._on_change = on_change
        self._before = {name: getattr(state, name) for name in _SNAPSHOT_FIELDS}
        self._results = []
        self._index = 0

    def compose(self) -> ComposeResult:
        with Vertical(id="graph-search-box"):
            yield Static("Type to search files", id="graph-search-status", markup=False)
            yield Input(placeholder="Search - Tab/Shift+Tab cycle, Enter keeps, Esc cancels", id="graph-search-input")

    def on_mount(self) -> None:
        self.query_one("#graph-search-input", Input).focus()

    def _status(self, text: str) -> None:
        self.query_one("#graph-search-status", Static).update(text)

    def _apply(self) -> None:
        node = self._results[self._index]
        self.state.select_id(node.id, self._w, self._h)
        self._status("%d/%d  %s  (%s)" % (self._index + 1, len(self._results), node.label, node.id))
        if self._on_change is not None:
            self._on_change()

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()
        self._results = search_nodes(self.state.order, event.value)
        self._index = 0
        if self._results:
            self._apply()
        elif event.value.strip():
            self._status("No matches")
        else:
            self._status("Type to search files")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(True)

    def action_cycle(self, delta: int) -> None:
        if self._results:
            self._index = (self._index + delta) % len(self._results)
            self._apply()

    def action_cancel(self) -> None:
        for name, value in self._before.items():
            setattr(self.state, name, value)
        if self._on_change is not None:
            self._on_change()
        self.dismiss(False)


class GraphView(Widget, can_focus=True):
    DEFAULT_CSS = f"GraphView {{ width: 100%; height: 100%; background: {THEME['bg']}; }}"
    BINDINGS = [
        Binding("tab", "select(1)", "Next", show=False),
        Binding("shift+tab", "select(-1)", "Previous", show=False),
        Binding("left,h", "pan(-4,0)", "Pan", show=False),
        Binding("right,l", "pan(4,0)", "Pan", show=False),
        Binding("up,k", "pan(0,-2)", "Pan", show=False),
        Binding("down,j", "pan(0,2)", "Pan", show=False),
        Binding("plus,equals_sign", "zoom(1.2)", "Zoom in", show=False),
        Binding("minus,underscore", "zoom(0.8333333)", "Zoom out", show=False),
        Binding("a", "rotate(-0.12,0)", "Rotate", show=False),
        Binding("d", "rotate(0.12,0)", "Rotate", show=False),
        Binding("w", "rotate(0,-0.1)", "Rotate", show=False),
        Binding("s", "rotate(0,0.1)", "Rotate", show=False),
        Binding("f", "search", "Search", show=False),
        Binding("0", "fit", "Fit", show=False),
        Binding("r", "reset", "Reset", show=False),
        Binding("v", "toggle_3d", "2D/3D", show=False),
        Binding("o", "open", "Open", show=False),
        Binding("q,escape", "app.quit", "Quit", show=False),
    ]

    def __init__(self, state: ViewState):
        super().__init__()
        self.state = state
        self._needs_fit = True
        self._fit_size = None
        self._drag = None
        self._moved = False

    def _dims(self):
        return self.size.width, self.size.height

    def render(self):
        w, h = self._dims()
        grid = Grid(max(w, 1), max(h, 1))
        if w < 1 or h < 1:
            return grid.to_rich()
        if self._needs_fit:
            self.state.fit(w, h)
            self._needs_fit = False
        render_frame(grid, self.state)
        return grid.to_rich()

    def on_resize(self, event=None) -> None:
        # Only refit on a real size change: popping the viewer must leave the view untouched.
        size = getattr(event, "size", None)
        if size is not None and size == self._fit_size:
            return
        self._fit_size = size
        self._needs_fit = True

    # -- actions ---------------------------------------------------------
    def action_open(self) -> None:
        node = self.state.selected_node
        if node is None:
            return
        path = source_path_for(self.state.graph, node.id)
        if path is None:
            self.app.notify("%s cannot be opened (missing or outside the wiki)" % node.label, severity="warning", markup=False)
            return
        self.app.push_screen(MarkdownViewerScreen(path, node.id))

    def action_search(self) -> None:
        self.app.push_screen(GraphSearchScreen(self.state, self._dims(), self.refresh))

    def action_select(self, delta: int) -> None:
        self.state.select(delta, *self._dims())
        self.refresh()

    def action_pan(self, dx: float, dy: float) -> None:
        self.state.pan(dx, dy)
        self.refresh()

    def action_zoom(self, factor: float) -> None:
        self.state.zoom_by(factor)
        self.refresh()

    def action_rotate(self, dyaw: float, dpitch: float) -> None:
        self.state.rotate(dyaw, dpitch)
        self.refresh()

    def action_fit(self) -> None:
        self.state.fit(*self._dims())
        self.refresh()

    def action_reset(self) -> None:
        self.state.reset(*self._dims())
        self.refresh()

    def action_toggle_3d(self) -> None:
        self.state.set_3d(not self.state.mode3d, *self._dims())
        self.refresh()

    # -- mouse -----------------------------------------------------------
    def on_mouse_down(self, event) -> None:
        self._drag = (event.x, event.y)
        self._moved = False
        self.capture_mouse()

    def on_mouse_move(self, event) -> None:
        if self._drag is None:
            return
        dx, dy = event.x - self._drag[0], event.y - self._drag[1]
        if dx == 0 and dy == 0:
            return
        self._moved = True
        self._drag = (event.x, event.y)
        if self.state.mode3d:
            self.state.rotate(dx * 0.06, -dy * 0.1)
        else:
            self.state.pan(-dx, -dy)
        self.refresh()

    def on_mouse_up(self, event) -> None:
        self.release_mouse()
        moved, self._drag = self._moved, None
        if moved:
            return
        w, h = self._dims()
        node_id = self.state.pick(event.x, event.y, w, h)
        if not node_id:
            return
        selected = self.state.selected_node
        if selected is not None and selected.id == node_id:
            self.action_open()  # second click on the selected node opens it
            return
        self.state.select_id(node_id, w, h)
        self.refresh()

    def on_mouse_scroll_up(self, event) -> None:
        self.action_zoom(1.15)

    def on_mouse_scroll_down(self, event) -> None:
        self.action_zoom(1 / 1.15)


class WikiGraphApp(App):
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding("ctrl+c", "quit", "Quit", show=False, priority=True)]

    def __init__(self, state: ViewState):
        super().__init__()
        self.state = state

    def compose(self) -> ComposeResult:
        yield GraphView(self.state)

    def on_mount(self) -> None:
        self.query_one(GraphView).focus()
