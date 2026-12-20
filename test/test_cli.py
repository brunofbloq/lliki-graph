import contextlib
import io
import json
import os
import unittest

from support import SAMPLE, WikiCase

from lliki_graph import cli


class CliTest(WikiCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_json_accepts_repo_root_and_wiki_dir(self):
        repo = self.make_wiki(SAMPLE)
        for path in (repo, os.path.join(repo, "wiki")):
            code, out, _ = self.run_cli(path, "--json")
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["rootId"], "wiki-index.md")
            self.assertEqual(len(data["nodes"]), 7)
            self.assertEqual(data["unresolved"], [{"from": "wiki-index.md", "target": "ghost", "reason": "missing"}])

    def test_print_is_static_and_deterministic(self):
        repo = self.make_wiki(SAMPLE)
        a = self.run_cli(repo, "--print", "--width", "100", "--height", "30", "--seed", "3")
        b = self.run_cli(repo, "--print", "--width", "100", "--height", "30", "--seed", "3")
        self.assertEqual(a[0], 0)
        self.assertEqual(a, b)
        self.assertIn("wiki/wiki-index.md", a[1])
        self.assertIn("docs-index", a[1])
        self.assertEqual(len(a[1].rstrip("\n").split("\n")), 30)
        self.assertEqual(a[2], "")

    def test_non_tty_falls_back_to_static_frame(self):
        code, out, _ = self.run_cli(self.make_wiki(SAMPLE), "--2d")
        self.assertEqual(code, 0)
        self.assertIn("wiki/wiki-index.md", out)

    def test_help_mentions_options(self):
        code, out, _ = self.run_cli("--help")
        self.assertEqual(code, 0)
        for opt in ("--print", "--json", "--2d", "--width", "--height", "--seed"):
            self.assertIn(opt, out)

    def test_missing_wiki_and_bad_size_fail(self):
        code, _, err = self.run_cli(self.make_wiki({"x.md": ""}), "--print")
        self.assertEqual(code, 1)
        self.assertIn("wiki-index.md", err)
        self.assertEqual(self.run_cli(self.make_wiki(SAMPLE), "--width", "5")[0], 2)


if __name__ == "__main__":
    unittest.main()
