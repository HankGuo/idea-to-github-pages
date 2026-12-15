import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from scripts.bundle import bundle
from scripts.packet import page_budgets, read_manifest, sha
from scripts.pages import Project, report_html, write_review
from scripts.portable import Compiler, Unsupported

BASE = Path(__file__).resolve().parents[1]


def convert(text, name="docs/index.html", limit=10):
    return Compiler(text, name, "/tea/", limit).compile()


class Unit(unittest.TestCase):
    def test_literal_offsets_and_non_markup(self):
        html = ('<!-- <a href="/leave"> -->\r\n<script>let q = \'<a href="/keep">\';</script>'
                '\r\n<a title="href=\'/leave\'"\n HREF = "/tea/list/?a=1&amp;b=2#ok">x</a>'
                '<a href="/#about">home</a><input checked><img src=/logo.svg>')
        result, edits = convert(html)
        self.assertEqual(result, html.replace("/tea/list/", "../list/").replace("/#about", "../#about")
                         .replace("src=/", "src=../"))
        self.assertEqual(edits[0], {"source":"docs/index.html", "line":4, "from":"/tea/list/", "to":"../list/"})
        self.assertEqual(len(edits), 3)
        self.assertNotIn("a=1", str(edits))
        self.assertEqual(convert(result), (result, []))

    def test_css_comments_contents_quotes_and_imports(self):
        src = '''/* url(/leave) */ @import "/theme.css";
        p::before {content:"url('/leave')"}
        body{background:URL( '/tea/a%20b.png?v=5' )} b{mask:url(/icon.svg#h)}'''
        emitted, edits = convert(src, "css/themes/blog.css")
        self.assertEqual(len(edits),3)
        self.assertEqual(emitted, src.replace('/theme.css','../../theme.css')
                         .replace('/tea/a%20b.png','../../a%20b.png').replace('/icon.svg','../../icon.svg'))

    def test_srcset_styles_and_protocols(self):
        src = ('<style>body{background:url(/a.png)}</style><i style="mask:url(/b.svg)"></i>'
               '<img srcset="data:image/png;base64,x 1x, /big.jpg 2x">'
               '<a href="https://example.org/">x</a><a href="//other.example.org">y</a>')
        emitted, edits = convert(src,"index.html")
        self.assertEqual(len(edits),3)
        self.assertEqual(emitted,src.replace('/a.png','./a.png').replace('/b.svg','./b.svg').replace('/big.jpg','./big.jpg'))

    def test_malformed_or_ambiguous(self):
        for src in ['<a href="/../x">','<a href="/a%2Fb">','<a href="/%2e%2e/hidden.html">',
                    '<img src="/x" src="/y">','<style>a{background:url(/a.png}</style>',
                    '<style>/* rest</style>']:
            with self.subTest(src=src), self.assertRaises(Unsupported):
                convert(src)
        with self.assertRaises(Unsupported):
            convert('<a href="/a"><a href="/b">', limit=1)

    def test_budget_counts_shared_and_cyclic_local_files_once(self):
        files = {"index.html":b"a"*10,"a.css":b"b"*20,"b.css":b"c"*30,"img.gif":b"z"*40}
        reverse = {"a.css":{"b.css","index.html"},"b.css":{"a.css"},"img.gif":{"a.css","index.html"}}
        report = page_budgets(files,reverse,100)
        self.assertEqual(report[0]["bytes"],100)
        self.assertEqual(report[0]["largest"],"img.gif")
        self.assertFalse(report[0]["over"])
        self.assertTrue(page_budgets(files,reverse,99)[0]["over"])

    def test_limited_prefix(self):
        text, _ = convert('<a href="/teapot/">a</a><a href="/tea/">b</a><a href="guide/">c</a>',"index.html")
        self.assertEqual(text,'<a href="./teapot/">a</a><a href="./">b</a><a href="guide/">c</a>')


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root / "site"
        (self.site/"guide").mkdir(parents=True)
        (self.site/"index.html").write_text(
            '<link rel="stylesheet" href="/theme.css?test=do-not-print"><a href="/guide/#book">Go</a>'
            '<img src="/old.svg"><a href="/extra.html">Extra</a>', encoding="utf-8-sig")
        (self.site/"theme.css").write_text('@import "/more.css";')
        (self.site/"more.css").write_text('@import "/theme.css";p{background:url("/shared.svg")}')
        (self.site/"shared.svg").write_text("<svg/>")
        (self.site/"old.svg").write_text("<svg/>")
        (self.site/"guide/index.html").write_text('<link href="/theme.css"><i id="book">Book</i>')
        (self.site/"extra.html").write_text('<a href="/">Home</a>')
        (self.site/"private.html").write_text("do-not-copy")

    def packet(self, name="review", previous=None):
        project = Project(self.site, "tea", relocate=True)
        result = project.run(previous=previous)
        self.assertEqual(result["issues"], [])
        review = self.root / name
        write_review(review, project, result)
        return review, read_manifest(review/"manifest.json")

    def test_no_source_mutation_nonportable_default_and_minimal_artifact(self):
        original = (self.site/"index.html").read_bytes()
        self.assertEqual(Project(self.site,"tea").run()["status"], "blocked")
        review, data = self.packet()
        self.assertNotIn("do-not-print",str(data))
        self.assertEqual(original,(self.site/"index.html").read_bytes())
        emitted = (review/"preview/tea/index.html").read_bytes()
        self.assertTrue(emitted.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"./theme.css?test=do-not-print",emitted)
        out = self.root / "one.zip"
        result = bundle(review,data["fingerprint"],out)
        self.assertEqual(result["zip_sha256"],sha(out.read_bytes()))
        with ZipFile(out) as z:
            self.assertEqual(z.read("index.html"),emitted)
            self.assertNotIn("private.html",z.namelist())
            self.assertNotIn("manifest.json",z.namelist())
            self.assertNotIn("review.html",z.namelist())
            self.assertEqual(len(z.namelist()),7)
        bundle(review,data["fingerprint"],self.root/"two.zip")
        self.assertEqual(out.read_bytes(),(self.root/"two.zip").read_bytes())
        with self.assertRaises(FileExistsError):
            bundle(review,data["fingerprint"],out)

    def test_asset_impact_through_cycles_not_navigation(self):
        _, prev = self.packet()
        (self.site/"shared.svg").write_text("<svg>updated</svg>")
        _, data = self.packet("after",prev)
        self.assertEqual(data["delta"]["changed"],["shared.svg"])
        self.assertEqual(data["delta"]["review_pages"],["guide/index.html","index.html"])
        self.assertEqual(data["delta"]["byte_delta"],len("updated")+5)
        (self.site/"index.html").write_text('<a href="/extra.html">only</a><img src="/new.svg">')
        (self.site/"new.svg").write_text("<svg/>")
        _, delta = self.packet("different",prev)
        self.assertEqual(delta["delta"]["added"],["new.svg"])
        self.assertIn("old.svg",delta["delta"]["removed"])
        self.assertNotIn("private.html",str(delta))

    def test_binding_inventory_and_no_partial_zip(self):
        for i,operation in enumerate(("expect","size","contents","extra","missing","link","manifest")):
            with self.subTest(operation=operation):
                review, data = self.packet("review"+str(i))
                target = review/"preview/tea/old.svg"
                fingerprint = data["fingerprint"]
                if operation == "expect":
                    fingerprint = "0"*64
                elif operation == "size":
                    target.write_text("<svg>changed</svg>")
                elif operation == "contents":
                    target.write_text("<SVG/>")
                elif operation == "extra":
                    target.with_name("draft.html").write_text("private")
                elif operation == "missing":
                    from os import rename
                    rename(target,self.root/"moved")
                elif operation == "link":
                    target.with_name("other.svg").symlink_to(target)
                elif operation == "manifest":
                    data["project"] = "other"
                    (review/"manifest.json").write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    bundle(review,fingerprint,self.root/"out.zip")
                self.assertFalse((self.root/"out.zip").exists())

    def test_unresolved_issues_block_export(self):
        for i,html in enumerate(['   ', '<img src="/OLD.svg">','<img src="/missing.png">','<base href="/">',
                                 '<a href="/guide/#missing">','<img src="//example.org/test.png">',
                                 '<img src="/%2e%2e/logo.png">','<img src="https://example.org/media.jpg">',
                                 '<a href="&#47;tea/guide/">link</a>']):
            with self.subTest(html=html):
                (self.site/"index.html").write_text(html)
                project = Project(self.site,"tea",relocate=True)
                result = project.run()
                self.assertEqual(result["status"],"blocked")
                self.assertNotIn("fingerprint",result)
                self.assertNotIn('id="fingerprint"',report_html(result))
                dest = self.root / ("blocked"+str(i))
                write_review(dest,project,result)
                self.assertFalse((dest/"preview").exists())
                with self.assertRaises(ValueError):
                    bundle(dest,"0"*64,self.root/"bad.zip")

    def test_per_page_gate_and_manual_warnings(self):
        (self.site/"index.html").write_text('<script>console.log("demo")</script><form></form><img src="/old.svg">')
        (self.site/"old.svg").write_bytes(b" " * 1024)
        project = Project(self.site,"tea",relocate=True)
        result = project.run(page_kib=1)
        self.assertTrue(result["footprint"][0]["over"])
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["issues"][0]["code"],"budget")
        self.assertEqual(len(result["manual"]["index.html"]),2)
        self.assertEqual(Project(self.site,"tea",relocate=True).run(page_kib=2)["status"],"review")
        with self.assertRaises(ValueError):
            Project(self.site,"tea").run(page_kib=-1)

    def test_cli_diff_exit_and_bytes(self):
        review,_ = self.packet()
        cmd=[sys.executable,BASE/"scripts/pages.py",self.site,"--project","tea","--json","--portable",
             "--compare",review/"manifest.json","--out",self.root/"copy"]
        result=json.loads(subprocess.run(cmd,check=True,capture_output=True).stdout)
        self.assertEqual(result["delta"]["review_pages"],[])
        pack = [sys.executable,BASE/"scripts/bundle.py",self.root/"copy","--out",self.root/"release.zip","--expect"]
        self.assertEqual(subprocess.run([*pack,"wrong"],capture_output=True).returncode,2)
        rc = json.loads(subprocess.run([*pack,result["fingerprint"]],check=True,capture_output=True).stdout)
        self.assertFalse(rc["uploaded"])
        self.assertEqual(rc["files"],7)
