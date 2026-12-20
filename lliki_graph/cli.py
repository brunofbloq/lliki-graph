"""`lliki-graph` entry point."""

from __future__ import annotations

import argparse
import json
import os
import sys

from .layout import layout_graph
from .render import Grid, render_frame
from .view import ViewState
from .wiki import WikiError, find_wiki_dir, load_wiki_graph

DESCRIPTION = """\
Visualizes the wiki index tree starting at <repo>/wiki/wiki-index.md (any *-index.md is expanded).
On a terminal it opens an interactive full-screen graph; the 3D view is a CPU projection drawn with
text cells (no GPU needed). --print and non-terminal output render one static 2D frame."""

EPILOG = """\
keys: Tab/Shift+Tab select, arrows/hjkl pan, +/- or wheel zoom, f search, 0 fit, drag pan (rotate in 3D),
click select (click the selected node again, or press o, to open its markdown), v toggle 3D/2D,
a/d w/s rotate and r reset (3D), q quit.
in the markdown viewer: f search (Enter keeps highlights and returns to reading), Esc clears an open
search, otherwise returns to the graph; j/k or arrows scroll."""


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lliki-graph", description=DESCRIPTION, epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("path", nargs="?", default=".", help="repository root (containing wiki/) or the wiki directory")
    p.add_argument("--2d", dest="two_d", action="store_true", help="start in the flat 2D view instead of 3D")
    p.add_argument("--print", dest="print_", action="store_true", help="render one static 2D frame to stdout (no TTY needed)")
    p.add_argument("--json", action="store_true", help="print the discovered graph as JSON")
    p.add_argument("--width", type=int, default=120, help="--print frame width (default 120)")
    p.add_argument("--height", type=int, default=40, help="--print frame height (default 40)")
    p.add_argument("--seed", type=int, default=42, help="layout seed (default 42)")
    return p


def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    if args.width < 20 or args.height < 6:
        parser.error("--width must be >= 20 and --height >= 6")

    try:
        graph = load_wiki_graph(find_wiki_dir(os.path.abspath(args.path)))
    except WikiError as exc:
        print("lliki-graph: %s" % exc, file=sys.stderr)
        return 1

    if hasattr(sys.stdout, "reconfigure"):  # box-drawing glyphs must survive legacy code pages
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.json:
        print(json.dumps(graph.to_dict(), indent=2))
        return 0

    pos = layout_graph(graph, seed=args.seed)

    if args.print_ or not (sys.stdout.isatty() and sys.stdin.isatty()):
        state = ViewState(graph, pos, seed=args.seed)
        grid = Grid(args.width, args.height)
        state.fit(args.width, args.height)
        render_frame(grid, state)
        print(grid.to_string())
        return 0

    from .app import WikiGraphApp  # imported lazily: --help/--json/--print stay fast

    WikiGraphApp(ViewState(graph, pos, seed=args.seed, mode3d=not args.two_d)).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
