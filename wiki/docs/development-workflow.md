# Development Workflow and Commands

These requirements describe the Python working tree, not the implementation
in HEAD. See [[docs/project-overview|Project Overview]] for the unresolved migration status.

## Prerequisites

`pyproject.toml` requires Python `>=3.9` and Textual `>=8.0,<9`. Builds use
`setuptools.build_meta` with `setuptools>=70.1`. The package declares the
`lliki-graph` console script.

## CI: Install, Test and Build

On pushes, pull requests and manual runs, `.github/workflows/wheels.yml` tests
Python `3.9` and `3.13` on each of `windows-latest`, `ubuntu-latest` and
`macos-latest`. All six combinations use the same commands, in order, from
the repository root:

```sh
python -m pip install --upgrade pip build
python -m pip install -e .
python -m unittest discover -s test -v
python -m build --wheel
python test/smoke_wheel.py
```

The workflow tests the editable installation before building the wheel and
running the wheel smoke check. It defines no separate static analysis or
artifact upload step.

## Test Coverage Map

The `test/` directory contains `test_cli.py`, `test_graph_search.py`,
`test_layout_render.py`, `test_tui.py`, `test_viewer.py` and `test_wiki.py`,
plus `support.py` and the wheel smoke check `smoke_wheel.py`.
