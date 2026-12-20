"""Seeded Fruchterman-Reingold layout with folder cohesion (deterministic for a given seed)."""

from __future__ import annotations

import math
from typing import Dict, Tuple

from .wiki import WikiGraph

M32 = 0xFFFFFFFF


def mulberry32(seed: int):
    """Small deterministic PRNG so layouts are reproducible."""
    a = seed & M32

    def rand() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & M32
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & M32
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & M32)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296.0

    return rand


def layout_graph(graph: WikiGraph, seed: int = 42, iterations: int = 0, k: float = 4.0) -> Dict[str, Tuple[float, float]]:
    """Positions keyed by node id, re-centered so the root index is the origin.

    `iterations` defaults to 500, reduced for big graphs (pairwise repulsion is O(n^2) in pure
    Python) so the layout stays interactive; the result is still deterministic.
    """
    rand = mulberry32(seed)
    nodes = graph.nodes
    n = len(nodes)
    if not iterations:
        pairs = max(1, n * (n - 1) // 2)
        iterations = max(40, min(500, 1_500_000 // pairs))

    folders = sorted({nd.folder for nd in nodes})
    sector_of = {f: i for i, f in enumerate(folders)}
    index = {nd.id: i for i, nd in enumerate(nodes)}
    px = [0.0] * n
    py = [0.0] * n
    for i, nd in enumerate(nodes):
        if nd.kind == "root":
            continue
        sector = sector_of[nd.folder]
        angle = ((sector + 0.5) / len(folders)) * math.pi * 2 + (rand() - 0.5) * 1.1
        radius = k * (0.8 + nd.depth * 1.2) * (0.7 + rand() * 0.6)
        px[i] = math.cos(angle) * radius
        py[i] = math.sin(angle) * radius * 0.7

    links = [(index[e.from_], index[e.to]) for e in graph.edges if e.from_ in index and e.to in index]
    members: Dict[str, list] = {}
    for i, nd in enumerate(nodes):
        if nd.kind != "missing" and nd.folder != "":
            members.setdefault(nd.folder, []).append(i)

    k2 = k * k
    for it in range(iterations):
        temp = k * 0.6 * (1 - it / iterations) + 0.01
        dx = [0.0] * n
        dy = [0.0] * n

        for i in range(n):
            xi = px[i]
            yi = py[i]
            for j in range(i + 1, n):
                ex = xi - px[j]
                ey = yi - py[j]
                d2 = ex * ex + ey * ey
                if d2 < 1e-4:
                    ex = rand() - 0.5
                    ey = rand() - 0.5
                    d2 = ex * ex + ey * ey + 1e-4
                f = k2 / d2
                fx = ex * f
                fy = ey * f
                dx[i] += fx
                dy[i] += fy
                dx[j] -= fx
                dy[j] -= fy

        for a, b in links:
            ex = px[a] - px[b]
            ey = py[a] - py[b]
            d = math.sqrt(ex * ex + ey * ey) + 1e-6
            f = d / k
            dx[a] -= ex * f
            dy[a] -= ey * f
            dx[b] += ex * f
            dy[b] += ey * f

        # Folder cohesion + weak gravity.
        for idxs in members.values():
            cx = sum(px[i] for i in idxs) / len(idxs)
            cy = sum(py[i] for i in idxs) / len(idxs)
            for i in idxs:
                dx[i] += (cx - px[i]) * 0.9
                dy[i] += (cy - py[i]) * 0.9
        for i in range(n):
            dx[i] -= px[i] * 0.15
            dy[i] -= py[i] * 0.15

        for i in range(n):
            length = math.hypot(dx[i], dy[i])
            if length > 0:
                step = min(length, temp)
                px[i] += dx[i] / length * step
                py[i] += dy[i] / length * step

    r = index.get(graph.root_id, 0)
    rx, ry = (px[r], py[r]) if n else (0.0, 0.0)
    return {nd.id: (px[i] - rx, py[i] - ry) for i, nd in enumerate(nodes)}
