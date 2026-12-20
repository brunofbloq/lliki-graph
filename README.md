<p align="center"><img src="docs/assets/favicon.svg" alt="lliki-g logo" width="96" height="96"></p>

# lliki-graph

Terminal graph visualizer for index-linked wiki trees. It reads the wiki of a
[lliki](https://github.com/brunofbloq/lliki) repository, starting at
`wiki/wiki-index.md` (any `*-index.md` is expanded), and shows the pages and
their links as an interactive graph. Built on [Textual](https://textual.textualize.io/).

- **2D and 3D views.** The 3D view is a CPU projection drawn with text cells, so it needs no GPU.
- **Markdown viewer.** Open a node's page in the terminal, with in-page search.
- **Search, pan, zoom, rotate** with keyboard or mouse.
- **Scriptable output.** `--print` renders one static frame and `--json` dumps the graph, so both work without a TTY.

Part of the lliki project:

- [brunofbloq/lliki](https://github.com/brunofbloq/lliki): a local, human-readable repository wiki that helps coding agents keep context and continuity.
- [brunofbloq/lliki-website](https://github.com/brunofbloq/lliki-website): the landing page, live at <https://brunofbloq.github.io/lliki-website/>.

## Demo

Rotating 3D view of the [lliki](https://github.com/brunofbloq/lliki) repository's own wiki (60 nodes, 62 links):

![Animated 3D demo of lliki-graph](docs/assets/demo-3d.gif)

| 3D view | 2D view |
| --- | --- |
| ![3D graph](docs/assets/graph-3d.png) | ![2D graph](docs/assets/graph-2d.png) |

The images are rendered headlessly from the same cell grid the TUI draws:
`python scripts/render_demo.py path/to/repo docs/assets` (needs `pip install pillow`).

## Install

Requires Python 3.9 or newer.

```sh
pip install lliki-graph
```

To try a pre-release from TestPyPI (Textual is not hosted there, so keep PyPI as the extra index):

```sh
pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ lliki-graph
```

## Usage

```sh
lliki-graph                 # graph of ./wiki (interactive on a terminal, 3D by default)
lliki-graph path/to/repo    # repo root containing wiki/, or the wiki directory itself
lliki-graph --2d            # start in the flat 2D view
lliki-graph --print         # one static 2D frame on stdout
lliki-graph --json          # discovered graph as JSON
```

Options: `--width`, `--height` (size of the `--print` frame, default 120x40) and `--seed` (layout seed, default 42).
`python -m lliki_graph` works too.

| Key | Action |
| --- | --- |
| `Tab` / `Shift+Tab` | select next / previous node |
| arrows, `h j k l` | pan |
| `+` `-`, mouse wheel | zoom |
| `f` | search |
| `0` | fit the graph to the screen |
| click, drag | select, pan (rotate in 3D) |
| click selected node, or `o` | open its markdown |
| `v` | toggle 3D / 2D |
| `a` `d` `w` `s`, `r` | rotate / reset rotation (3D) |
| `q` | quit |

In the markdown viewer: `f` searches (`Enter` keeps the highlights and returns to reading),
`Esc` clears an open search or returns to the graph, `j`/`k` or arrows scroll.

## How it works

1. **Discover.** `wiki.py` starts at `wiki/wiki-index.md`, reads its `[[wikilinks]]` (code blocks are ignored) and
   expands every `*-index.md` it finds, breadth first. Any other page is a leaf. Cycles and duplicate links collapse.
   Links that point to missing files are drawn as red `missing` nodes. Links that escape the wiki directory, including
   through symlinks, are reported as `outside` and never read.
2. **Lay out.** `layout.py` runs a seeded Fruchterman-Reingold force layout, with extra pull between pages of the
   same folder so each folder forms a colored cluster. The root index sits at the origin, and the same `--seed` always
   gives the same picture.
3. **Render.** `view.py` projects nodes to the screen: flat in 2D, or rotated by yaw and pitch with perspective and
   depth shading in 3D. `render.py` draws nodes, edges and labels into a grid of colored text cells. The 3D view is
   pure CPU math, which is why no GPU is needed.
4. **Interact.** `app.py` shows that grid in a Textual app and handles keys and mouse. Opening a node shows its
   markdown in `viewer.py`. `--print` and `--json` skip the UI and use the same grid and graph.

## Develop and test locally

```sh
git clone https://github.com/brunofbloq/lliki-graph.git
cd lliki-graph
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip build
python -m pip install -e .

python -m unittest discover -s test -v   # run the test suite
python -m build --wheel                  # build the wheel into dist/
python test/smoke_wheel.py               # check that the built wheel installs and runs
```

CI (`.github/workflows/wheels.yml`) runs the same steps on Windows, Linux and macOS with Python 3.9 and 3.13.

Layout: `lliki_graph/` is the package (`wiki.py` parses the wiki, `layout.py` places nodes,
`render.py` and `view.py` draw and hold view state, `app.py` and `viewer.py` are the Textual UI,
`cli.py` is the entry point). Tests are in `test/`. Project knowledge lives in `wiki/`; start at
[`wiki/wiki-index.md`](wiki/wiki-index.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full guide. In short:

1. Open an issue to discuss larger changes.
2. Fork, then create a branch from `main`.
3. Keep changes small and focused, and add or update tests under `test/`.
4. Run `python -m unittest discover -s test -v` and make sure it passes.
5. Open a pull request describing what changed and why. CI must be green.

If you use a coding agent, read [`AGENTS.md`](AGENTS.md) first. Do not commit secrets, tokens or local state
(for example `wiki/tasks/scratchpad.md`, which is git-ignored).

## Publishing

Releases go to (Test)PyPI through `.github/workflows/publish-testpypi.yml`. Bump `version` in
`pyproject.toml`, then run the workflow from the Actions tab or push a `v*` tag. It uses PyPI
Trusted Publishing, so no API token is stored in the repo.

## License and security

[MIT](LICENSE). Report vulnerabilities privately, see [SECURITY.md](SECURITY.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Knowledge base

- [Knowledge base](wiki/wiki-index.md)
- [Documentation](wiki/docs/docs-index.md)
- [Technical decisions](wiki/decisions.md)
- [Lessons learned](wiki/lessons_learned.md)
- [Development tasks](wiki/tasks/tasks-index.md)
