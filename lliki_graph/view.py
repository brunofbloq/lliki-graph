"""View state: selection, zoom/pan, and a CPU projection that gives a 2D or a text-mode 3D view.

The 3D view lifts the 2D layout with a deterministic per-node depth, rotates it around the root
(yaw/pitch) and applies a mild perspective. It is drawn with ordinary terminal cells, so it needs
no GPU and behaves the same on every platform.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .layout import M32, mulberry32
from .wiki import WikiGraph, WikiNode

TOP_ROWS = 2
BOTTOM_ROWS = 2
HOME_YAW = 0.6
HOME_PITCH = 0.4
MAX_PITCH = 1.45


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def node_depths(graph: WikiGraph, seed: int = 42) -> Dict[str, float]:
    """Deterministic z offsets: alternate sides per folder and grow with tree depth."""
    rand = mulberry32((seed ^ 0x9E3779B9) & M32)
    folders = {f: i for i, f in enumerate(sorted({n.folder for n in graph.nodes}))}
    out = {}
    for n in graph.nodes:
        side = 1 if folders[n.folder] % 2 == 0 else -1
        if n.kind == "root":
            out[n.id] = 0.0
        else:
            out[n.id] = side * (0.5 + rand() * 0.5) * n.depth * 1.4 + (rand() - 0.5) * 1.2
    return out


def search_nodes(nodes, query: str) -> List[WikiNode]:
    """Case-insensitive literal search over real nodes (root/index/leaf).

    Ranked: exact label, label prefix, label substring, then path (id) substring; ties break on the
    casefolded label, then the casefolded id, so the order is stable.
    """
    q = (query or "").strip().casefold()
    if not q:
        return []
    ranked = []
    for n in nodes:
        if n.kind not in ("root", "index", "leaf"):
            continue
        label, nid = n.label.casefold(), n.id.casefold()
        if label == q:
            rank = 0
        elif label.startswith(q):
            rank = 1
        elif q in label:
            rank = 2
        elif q in nid:
            rank = 3
        else:
            continue
        ranked.append((rank, label, nid, n))
    ranked.sort(key=lambda t: t[:3])
    return [t[3] for t in ranked]


class ViewState:
    def __init__(self, graph: WikiGraph, pos: Dict[str, Tuple[float, float]], seed: int = 42, mode3d: bool = False):
        self.graph = graph
        self.pos = pos
        self.order = graph.nodes
        self.by_id = {n.id: n for n in graph.nodes}
        self.degree = {n.id: [0, 0] for n in graph.nodes}  # [in, out]
        for e in graph.edges:
            self.degree[e.from_][1] += 1
            self.degree[e.to][0] += 1
        self.z = node_depths(graph, seed)
        self.extent = max(
            [math.hypot(pos[n.id][0], pos[n.id][1], self.z[n.id]) for n in graph.nodes if n.id in pos] or [1.0]
        )
        self.mode3d = mode3d
        self.yaw = HOME_YAW
        self.pitch = HOME_PITCH
        self.cx = 0.0
        self.cy = 0.0
        self.zoom = 1.0
        self.selected = 0

    @property
    def selected_node(self) -> Optional[WikiNode]:
        return self.order[self.selected] if 0 <= self.selected < len(self.order) else None

    @staticmethod
    def viewport_height(h: int) -> int:
        return max(1, h - TOP_ROWS - BOTTOM_ROWS)

    def _view_xyz(self, node_id: str) -> Optional[Tuple[float, float, float]]:
        """Position in view space (x right, y down, depth: larger is nearer); None if behind the eye."""
        p = self.pos.get(node_id)
        if p is None:
            return None
        if not self.mode3d:
            return p[0], p[1], 0.0
        x, y, z = p[0], p[1], self.z[node_id]
        cyaw, syaw = math.cos(self.yaw), math.sin(self.yaw)
        x, z = x * cyaw + z * syaw, -x * syaw + z * cyaw
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        y, z = y * cp - z * sp, y * sp + z * cp
        eye = max(self.extent * 3.0, 8.0)
        if eye - z < 0.5:
            return None
        s = eye / (eye - z)
        return x * s, y * s, z

    def shade(self, depth: float) -> float:
        """Brightness factor in [0.45, 1]; farther nodes are dimmer (always 1 in 2D)."""
        if not self.mode3d:
            return 1.0
        return 0.45 + 0.55 * clamp((depth + self.extent) / (2 * self.extent + 1e-9), 0.0, 1.0)

    def fit(self, w: int, h: int) -> None:
        pts = [v for v in (self._view_xyz(i) for i in self.pos) if v is not None]
        if not pts:
            return
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        self.cx = (min(xs) + max(xs)) / 2
        self.cy = (min(ys) + max(ys)) / 2
        bw = max(max(xs) - min(xs), 1.0)
        bh = max(max(ys) - min(ys), 1.0)
        zx = (w - 24) / (2 * bw)
        zy = (self.viewport_height(h) - 4) / bh
        self.zoom = clamp(min(zx, zy), 0.1, 12.0)

    def to_screen(self, node_id: str, w: int, h: int) -> Optional[Tuple[int, int, float]]:
        v = self._view_xyz(node_id)
        if v is None:
            return None
        return (
            int(round(w / 2 + (v[0] - self.cx) * self.zoom * 2)),
            int(round(TOP_ROWS + self.viewport_height(h) / 2 + (v[1] - self.cy) * self.zoom)),
            v[2],
        )

    def pan(self, dx_cells: float, dy_cells: float) -> None:
        self.cx += dx_cells / (self.zoom * 2)
        self.cy += dy_cells / self.zoom

    def zoom_by(self, factor: float) -> None:
        self.zoom = clamp(self.zoom * factor, 0.1, 12.0)

    def rotate(self, dyaw: float, dpitch: float) -> None:
        """Orbit (3D only). Re-centers on the root so the scene stays in frame."""
        if not self.mode3d:
            return
        self.yaw += dyaw
        self.pitch = clamp(self.pitch + dpitch, -MAX_PITCH, MAX_PITCH)

    def set_3d(self, on: bool, w: int, h: int) -> None:
        self.mode3d = on
        self.fit(w, h)

    def reset(self, w: int, h: int) -> None:
        self.yaw = HOME_YAW
        self.pitch = HOME_PITCH
        self.fit(w, h)

    def select(self, delta: int, w: int, h: int) -> None:
        n = len(self.order)
        if n == 0:
            return
        self.selected = (self.selected + delta) % n
        self.reveal(w, h)

    def select_id(self, node_id: str, w: int, h: int) -> None:
        for i, n in enumerate(self.order):
            if n.id == node_id:
                self.selected = i
                self.reveal(w, h)
                return

    def reveal(self, w: int, h: int) -> None:
        """Re-center on the selected node when it falls outside the viewport."""
        sel = self.selected_node
        p = self.to_screen(sel.id, w, h) if sel else None
        if sel is None or p is None:
            return
        inside = 4 <= p[0] < w - 4 and TOP_ROWS + 1 <= p[1] < h - BOTTOM_ROWS - 1
        if not inside:
            v = self._view_xyz(sel.id)
            if v is not None:
                self.cx, self.cy = v[0], v[1]

    def pick(self, sx: int, sy: int, w: int, h: int) -> Optional[str]:
        """Nearest node within a small screen-cell radius (nearer wins ties in 3D)."""
        best, best_d = None, math.inf
        for n in self.order:
            p = self.to_screen(n.id, w, h)
            if p is None:
                continue
            ddx, ddy = abs(p[0] - sx), abs(p[1] - sy)
            if ddx <= 2 and ddy <= 1:
                d = ddx / 2 + ddy - p[2] * 1e-6
                if d < best_d:
                    best_d, best = d, n.id
        return best
