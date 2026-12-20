"""Install the built wheel into a clean venv (Textual comes from PyPI) and smoke the CLI."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import venv
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def run(command, **kwargs):
    return subprocess.run(command, check=True, text=True, encoding="utf-8", capture_output=True, **kwargs)


def main():
    wheels = list((ROOT / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise AssertionError(f"expected exactly one wheel in dist/, found {len(wheels)}")
    wheel = wheels[0]
    if not wheel.name.endswith("-py3-none-any.whl"):
        raise AssertionError(f"wheel is not a pure-Python wheel: {wheel.name}")
    with zipfile.ZipFile(wheel) as zf:
        bad = [n for n in zf.namelist() if n.endswith((".js", ".node", ".dll", ".so", ".dylib")) or "_runtime" in n]
        if bad:
            raise AssertionError(f"wheel bundles non-Python runtime files: {bad}")

    with tempfile.TemporaryDirectory(prefix="lliki-graph-wheel-") as temp:
        temp = Path(temp)
        env_dir = temp / "venv"
        venv.EnvBuilder(with_pip=True).create(env_dir)
        scripts = env_dir / ("Scripts" if os.name == "nt" else "bin")
        python = scripts / ("python.exe" if os.name == "nt" else "python")
        executable = scripts / ("lliki-graph.exe" if os.name == "nt" else "lliki-graph")
        run([str(python), "-m", "pip", "install", str(wheel)])

        repo = temp / "repo"
        wiki = repo / "wiki"
        (wiki / "docs").mkdir(parents=True)
        (wiki / "wiki-index.md").write_text("[[docs/docs-index]]\n", encoding="utf-8")
        (wiki / "docs" / "docs-index.md").write_text("[[leaf]]\n", encoding="utf-8")
        (wiki / "docs" / "leaf.md").write_text("Leaf document.\n", encoding="utf-8")

        output = run([str(executable), "--print", str(repo)]).stdout
        for label in ("wiki-index", "docs-index", "leaf"):
            if label not in output:
                raise AssertionError(f"static graph output omitted {label!r}:\n{output}")
        if not re.search(r"3 nodes\s*·\s*2 edges\s*·\s*2 indexes\s*·\s*0 unresolved", output):
            raise AssertionError(f"unexpected graph counts in static output:\n{output}")

        data = json.loads(run([str(executable), "--json", str(repo)]).stdout)
        if len(data["nodes"]) != 3:
            raise AssertionError(f"unexpected --json output: {data}")

        help_output = run([str(executable), "--help"]).stdout
        if "--print" not in help_output:
            raise AssertionError(f"--help output did not describe --print:\n{help_output}")

        module_output = run([str(python), "-m", "lliki_graph", "--print", str(repo)], cwd=repo).stdout
        if "docs-index" not in module_output:
            raise AssertionError("python -m lliki_graph --print failed")
    print(f"ok: {wheel.name}")


if __name__ == "__main__":
    main()
