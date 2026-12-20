import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class WikiCase(unittest.TestCase):
    def make_wiki(self, files):
        tmp = tempfile.TemporaryDirectory(prefix="wiki-graph-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for rel, body in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        return str(root)


SAMPLE = {
    "wiki/wiki-index.md": "[[docs/docs-index]] [[notes/notes-index]] [[ghost]]",
    "wiki/docs/docs-index.md": "[[guide]] [[faq]]",
    "wiki/docs/guide.md": "",
    "wiki/docs/faq.md": "",
    "wiki/notes/notes-index.md": "[[todo]]",
    "wiki/notes/todo.md": "",
}
