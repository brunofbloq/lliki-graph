"""Render README demo images headlessly (no terminal needed): python scripts/render_demo.py <repo> <outdir>.

Draws the same cell grid the TUI shows into PNG/GIF with Pillow (pip install pillow).
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lliki_graph.layout import layout_graph  # noqa: E402
from lliki_graph.render import Grid, render_frame  # noqa: E402
from lliki_graph.view import ViewState  # noqa: E402
from lliki_graph.wiki import find_wiki_dir, load_wiki_graph  # noqa: E402

W, H, FS = 110, 32, 16
FONTS = [r"C:\Windows\Fonts\CascadiaMono.ttf", r"C:\Windows\Fonts\seguisym.ttf", r"C:\Windows\Fonts\consola.ttf"]
fonts = [ImageFont.truetype(p, FS) for p in FONTS if os.path.exists(p)]
CW, CH = int(fonts[0].getlength("M")), FS + 6


def font_for(ch):
    for f in fonts:
        if f.getmask(ch).getbbox() is not None:
            return f
    return fonts[0]


def to_image(grid):
    img = Image.new("RGB", (grid.width * CW, grid.height * CH), grid.style[0][0][1])
    d = ImageDraw.Draw(img)
    for y in range(grid.height):
        for x in range(grid.width):
            fg, bg, _bold = grid.style[y][x]
            px, py = x * CW, y * CH
            d.rectangle([px, py, px + CW - 1, py + CH - 1], fill=bg)
            ch = grid.ch[y][x]
            if ch != " ":
                d.text((px, py + 2), ch, fill=fg, font=font_for(ch))
    return img


def frame(state):
    grid = Grid(W, H)
    render_frame(grid, state)
    return to_image(grid)


def main(repo, out):
    os.makedirs(out, exist_ok=True)
    graph = load_wiki_graph(find_wiki_dir(os.path.abspath(repo)))
    pos = layout_graph(graph, seed=42)

    s3 = ViewState(graph, pos, seed=42, mode3d=True)
    s3.fit(W, H)
    s3.select(1, W, H)
    frame(s3).save(os.path.join(out, "graph-3d.png"), optimize=True)

    n = 48
    frames = []
    for _ in range(n):
        s3.rotate(2 * math.pi / n, 0)
        frames.append(frame(s3).convert("P", palette=Image.ADAPTIVE, colors=64))
    frames[0].save(os.path.join(out, "demo-3d.gif"), save_all=True, append_images=frames[1:], duration=90, loop=0, optimize=True)

    s2 = ViewState(graph, pos, seed=42, mode3d=False)
    s2.fit(W, H)
    s2.select(1, W, H)
    frame(s2).save(os.path.join(out, "graph-2d.png"), optimize=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
