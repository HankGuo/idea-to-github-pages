import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.pages import Document, Project, css_links, report_html, write_review

CLI = Path(__file__).resolve().parents[1] / "scripts/pages.py"


class Unit(unittest.TestCase):
    def test_css(self):
        self.assertEqual(list(css_links('/* url(x) */ @import "a.css"; a{background:url(../a.svg)}')), ["a.css", "../a.svg"])

    def test_document(self):
        doc = Document()
        doc.feed('<a href="#ok">ok</a><img srcset="a.jpg 1x,b.jpg 2x"><style>i{background:url(f.png)}</style>')
        self.assertEqual(doc.refs, [("#ok", True), ("a.jpg", False), ("b.jpg", False), ("f.png", False)])

    def test_invalid_project(self):
        for name in ("..", "a/b", "a?x", ""):
            with self.assertRaises(ValueError):
                Project(".", name)

    def test_controlled_host(self):
        project = Project(".", "tea", ["media.test"])
        for ref in ("https://media.test/media.png", "https://other.test/a"):
            project.link("index.html", ref, False)
        self.assertEqual([i["code"] for i in project.issues], ["external"])

    def test_no_leak(self):
        project = Project(".", "tea")
        project.link("index.html", "https://media.test/a?private=1234", False)
        self.assertNotIn("private", str(project.issues))


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root / "src"
        self.site.mkdir()

    def build(self, text):
        (self.site / "index.html").write_text(text)
        self.p = Project(self.site, "tea")
        return self.p.run()

    def test_path_breaks(self):
        (self.site / "Logo.png").write_bytes(b"asset")
        result = self.build('<img src="/Logo.png"><img src="logo.png"><a href="#missing"></a>')
        self.assertEqual({i["code"] for i in result["issues"]}, {"missing", "outside", "anchor"})
        write_review(self.root / "blocked", self.p, result)
        self.assertFalse((self.root / "blocked/preview").exists())

    def test_closed_graph(self):
        (self.site / "style.css").write_text('@import "style.css";i{background:url("image%20file.png")}')
        (self.site / "image file.png").write_bytes(b"image")
        (self.site / "private.html").write_text("not part of public pages")
        result = self.build('<link href="/tea/style.css?v=1"><a href="#a" id="a"></a>')
        self.assertEqual(result["issues"], [])
        self.assertEqual(len(result["files"]), 3)
        out = self.root / "review"
        write_review(out, self.p, result)
        self.assertFalse((out / "preview/tea/private.html").exists())
        with self.assertRaises(FileExistsError):
            write_review(out, self.p, result)
        with self.assertRaises(ValueError):
            write_review(self.site / "review", self.p, result)

    def test_outside_and_symlink(self):
        (self.site / "proxy").symlink_to(self.root, target_is_directory=True)
        result = self.build('<img src="proxy/a.svg"><img src="%2e%2e/a.svg"><img src=".hidden/a.svg">')
        self.assertEqual({i["code"] for i in result["issues"]}, {"outside", "blocked"})

    def test_review_escaped(self):
        result = self.build('<a href="#&lt;script&gt;"></a>')
        self.assertNotIn("<script>", report_html(result))

    def test_cli_exit(self):
        cmd = [sys.executable, CLI, self.site, "--project", "tea", "--json"]
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 1)
        self.build("<p>hello</p>")
        ok = subprocess.run(cmd, capture_output=True, check=True)
        self.assertEqual(json.loads(ok.stdout)["status"], "review")
