# Contributing

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Before you start

- Search [existing issues](https://github.com/brunofbloq/lliki-graph/issues) first.
- For anything larger than a small fix, open an issue to discuss it before coding.
- By contributing you agree that your work is released under the [MIT License](LICENSE).
- Be kind. See the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

```sh
git clone https://github.com/<you>/lliki-graph.git
cd lliki-graph
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip build
python -m pip install -e .
```

## Check your change

```sh
python -m unittest discover -s test -v
python -m build --wheel
python test/smoke_wheel.py
```

CI runs the same steps on Windows, Linux and macOS with Python 3.9 and 3.13.
Code must stay compatible with Python 3.9.

## Pull requests

1. Branch from `main`, keep the change small and focused.
2. Add or update tests in `test/`.
3. Add a line under `Unreleased` in [CHANGELOG.md](CHANGELOG.md) for user-visible changes.
4. Fill in the pull request template and make sure CI is green.

## Releases (maintainers)

Bump `version` in `pyproject.toml`, move the `Unreleased` notes under the new version in the
changelog, then push a tag such as `v0.1.0`. The release workflow builds, creates a GitHub
release with checksums and publishes to PyPI.
