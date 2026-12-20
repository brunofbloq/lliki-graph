"""Frame rendering into a plain cell grid (used by `--print`, tests and the Textual widget)."""

from __future__ import annotations

from typing import Dict, List, Tuple

from .view import BOTTOM_ROWS, TOP_ROWS, ViewState
from .wiki import WikiNode

THEME = {
    "bg": "#0b0f14",
    "bar": "#1b2330",
    "text": "#c9d1d9",
    "dim": "#6e7681",
    "hi": "#f0f6fc",
    "selBg": "#30363d",
    "missing": "#ff5f5f",
    "root": "#ffffff",
}
PALETTE = ["#5fafff", "#ffaf5f", "#87d787", "#ffd75f", "#d787d7", "#5fd7d7", "#ff87af", "#afaf5f"]
GLYPH = {"root": "◉", "index": "◆", "leaf": "●", "missing": "✖"}


def folder_colors(nodes: List[WikiNode]) -> Dict[str, str]:
    folders = sorted({n.folder for n in nodes if n.kind != "missing"})
    return {f: "#d2a8ff" if f == "" else PALETTE[i % len(PALETTE)] for i, f in enumerate(folders)}


def node_color(n: WikiNode, colors: Dict[str, str]) -> str:
    if n.kind == "missing":
        return THEME["missing"]
    if n.kind == "root":
        return THEME["root"]
    return colors.get(n.folder, THEME["text"])


def blend(fg: str, bg: str, t: float) -> str:
    def c(i: int) -> str:
        f = int(fg[1 + i * 2 : 3 + i * 2], 16)
        b = int(bg[1 + i * 2 : 3 + i * 2], 16)
        return "%02x" % int(round(b + (f - b) * t))

    return "#" + c(0) + c(1) + c(2)


def truncate(s: str, max_len: int) -> str:
    return s if len(s) <= max_len else s[: max(1, max_len - 1)] + "…"


def _edge_char(x0: int, y0: int, x1: int, y1: int) -> str:
    dx = abs(x1 - x0)
    dy = abs(y1 - y0) * 2  # cells are ~2x taller than wide
    if dy < dx * 0.4:
        return "─"
    if dx < dy * 0.4:
        return "│"
    return "╲" if (x1 - x0) * (y1 - y0) > 0 else "╱"


def _line(x0: int, y0: int, x1: int, y1: int):
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    x, y = x0, y0
    for _ in range(4000):
        yield x, y
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy


class Grid:
    """Fixed-size cell grid with per-cell colors; `to_string()` is the colorless view."""

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.ch = [[" "] * width for _ in range(height)]
        self.style = [[(THEME["text"], THEME["bg"], False)] * width for _ in range(height)]

    def put(self, x: int, y: int, ch: str, fg: str, bg: str = THEME["bg"], bold: bool = False) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.ch[y][x] = ch
            self.style[y][x] = (fg, bg, bold)

    def text(self, x: int, y: int, s: str, fg: str, bg: str = THEME["bg"], bold: bool = False) -> None:
        for i, ch in enumerate(s):
            self.put(x + i, y, ch, fg, bg, bold)

    def fill(self, x: int, y: int, w: int, h: int, bg: str) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.put(xx, yy, " ", THEME["text"], bg)

    def to_string(self) -> str:
        return "\n".join("".join(row).rstrip() for row in self.ch)

    def to_rich(self):
        """Rich `Text` with colors, for the Textual widget."""
        from rich.style import Style
        from rich.text import Text

        cache: Dict[Tuple[str, str, bool], Style] = {}
        out = Text(no_wrap=True, overflow="crop")
        for y in range(self.height):
            x = 0
            while x < self.width:
                st = self.style[y][x]
                run = x
                while run < self.width and self.style[y][run] == st:
                    run += 1
                style = cache.get(st)
                if style is None:
                    style = cache[st] = Style(color=st[0], bgcolor=st[1], bold=st[2])
                out.append("".join(self.ch[y][x:run]), style)
                x = run
            if y < self.height - 1:
                out.append("\n")
        return out


def render_frame(grid: Grid, state: ViewState) -> Tuple[int, int]:
    """Draw title, legend, edges, nodes, prioritized labels, status and footer.

    Returns `(labels_drawn, labels_total)`.
    """
    w, h = grid.width, grid.height
    bg = THEME["bg"]
    colors = folder_colors(state.graph.nodes)
    grid.fill(0, 0, w, h, bg)

    sel = state.selected_node
    neighbors = set()
    for e in state.graph.edges:
        if sel and e.from_ == sel.id:
            neighbors.add(e.to)
        if sel and e.to == sel.id:
            neighbors.add(e.from_)

    top = TOP_ROWS
    bottom = h - BOTTOM_ROWS - 1

    def in_view(x: int, y: int) -> bool:
        return 0 <= x < w and top <= y <= bottom

    screen = {}
    for n in state.order:
        p = state.to_screen(n.id, w, h)
        if p is not None:
            screen[n.id] = p

    # Edges
    for e in state.graph.edges:
        a = screen.get(e.from_)
        b = screen.get(e.to)
        target = state.by_id.get(e.to)
        if a is None or b is None or target is None:
            continue
        touches = sel is not None and (e.from_ == sel.id or e.to == sel.id)
        color = THEME["hi"] if touches else blend(node_color(target, colors), bg, 0.4 * state.shade((a[2] + b[2]) / 2))
        ch = _edge_char(a[0], a[1], b[0], b[1])
        for x, y in _line(a[0], a[1], b[0], b[1]):
            if (x == a[0] and y == a[1]) or (x == b[0] and y == b[1]):
                continue
            if in_view(x, y):
                grid.put(x, y, ch, color, bg)

    # Nodes (far to near so near ones win in 3D)
    occupied = set()
    drawable = [n for n in state.order if n.id in screen and in_view(screen[n.id][0], screen[n.id][1])]
    for n in sorted(drawable, key=lambda nd: screen[nd.id][2]):
        x, y, depth = screen[n.id]
        is_sel = sel is not None and sel.id == n.id
        color = node_color(n, colors)
        fg = blend(color, bg, 0.85) if n.kind == "leaf" and not is_sel else color
        if not is_sel:
            fg = blend(fg, bg, state.shade(depth))
        grid.put(x, y, GLYPH[n.kind], fg, THEME["selBg"] if is_sel else bg, n.kind != "leaf")
        if is_sel:
            grid.put(x - 1, y, "[", THEME["hi"], bg, True)
            grid.put(x + 1, y, "]", THEME["hi"], bg, True)
        for dx in (-1, 0, 1):
            occupied.add((x + dx, y))

    # Labels by priority: selected, root, neighbors, index nodes, then by degree.
    def prio(n: WikiNode) -> int:
        d = state.degree.get(n.id, [0, 0])
        degree = d[0] + d[1]
        if sel is not None and n.id == sel.id:
            return 1000
        if n.kind == "root":
            return 900
        if n.id in neighbors:
            return 500 + degree
        if n.kind == "index":
            return 400 + degree
        if n.kind == "missing":
            return 300
        return degree

    drawn = 0
    for n in sorted(drawable, key=lambda nd: -prio(nd)):
        px, py, _ = screen[n.id]
        is_sel = sel is not None and n.id == sel.id
        text = truncate(n.label, 28 if is_sel or n.kind != "leaf" else 22)
        n_chars = len(text)
        spots = [
            (px + 2, py),
            (px - 1 - n_chars, py),
            (px - n_chars // 2, py - 1),
            (px - n_chars // 2, py + 1),
        ]
        for sx, sy in spots:
            if sx < 0 or sx + n_chars > w or not in_view(sx, sy):
                continue
            if any((sx + i, sy) in occupied for i in range(-1, n_chars + 1)):
                continue
            if is_sel:
                color = THEME["hi"]
            elif n.kind == "leaf":
                color = blend(node_color(n, colors), bg, 0.8)
            else:
                color = node_color(n, colors)
            grid.text(sx, sy, text, color, bg, is_sel or n.kind != "leaf")
            for i in range(-1, n_chars + 1):
                occupied.add((sx + i, sy))
            drawn += 1
            break

    # Title bar
    g = state.graph
    indexes = sum(1 for n in g.nodes if n.kind in ("index", "root"))
    bar = THEME["bar"]
    grid.fill(0, 0, w, 1, bar)
    grid.text(1, 0, "wiki-graph", THEME["hi"], bar, True)
    root_text = "wiki/" + g.root_id
    grid.text(12, 0, root_text, THEME["text"], bar)
    if state.mode3d:
        tag = "[3D yaw %d° pitch %d°]" % (round(state.yaw * 57.29578) % 360, round(state.pitch * 57.29578))
    else:
        tag = "[2D]"
    grid.text(13 + len(root_text), 0, tag, THEME["dim"], bar)
    stats = "%d nodes · %d edges · %d indexes · %d unresolved" % (
        len(g.nodes), len(g.edges), indexes, len(g.unresolved)
    )
    grid.text(max(14 + len(root_text) + len(tag), w - len(stats) - 1), 0, stats, THEME["dim"], bar)

    # Legend row
    lx = 1
    for role, label in (("root", "root"), ("index", "index"), ("leaf", "doc"), ("missing", "missing")):
        col = THEME["root"] if role == "root" else THEME["missing"] if role == "missing" else THEME["text"]
        grid.text(lx, 1, GLYPH[role], col, bg, True)
        grid.text(lx + 2, 1, label, THEME["dim"], bg)
        lx += len(label) + 5
    lx += 1
    for folder, color in colors.items():
        name = "wiki/" if folder == "" else folder + "/"
        if lx + len(name) + 3 >= w:
            break
        grid.text(lx, 1, "■", color, bg)
        grid.text(lx + 2, 1, name, THEME["dim"], bg)
        lx += len(name) + 4

    # Status + footer
    grid.fill(0, h - 2, w, 1, bg)
    if sel is not None:
        d = state.degree.get(sel.id, [0, 0])
        where = 'unresolved link "%s"' % sel.label if sel.kind == "missing" else "wiki/" + sel.id
        info = "▸ %s · %s · depth %d · in %d out %d" % (where, sel.kind, sel.depth, d[0], d[1])
        grid.text(1, h - 2, truncate(info, w - 2), node_color(sel, colors), bg, True)
    grid.fill(0, h - 1, w, 1, bar)
    keys = (
        "Tab/S-Tab select · arrows/hjkl pan · +/- zoom · a/d w/s rotate · f search · 0 fit · o open · r reset · v 2D · q quit"
        if state.mode3d
        else "Tab/S-Tab select · arrows/hjkl pan · +/- zoom · f search · 0 fit · o open · drag pan · click select · v 3D · q quit"
    )
    grid.text(1, h - 1, truncate(keys, w - 2), THEME["dim"], bar)

    return drawn, len(state.order)
