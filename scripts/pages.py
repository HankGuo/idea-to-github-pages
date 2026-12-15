"""Local GitHub Pages project-site preflight. Never contacts GitHub or runs a build."""
import argparse
import hashlib
import json
import re
import sys
from collections import deque
from html import escape
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

ALLOWED = set("html htm js mjs css svg png jpg jpeg gif webp avif ico woff woff2 ttf mp3 ogg mp4 webm vtt webmanifest".split())
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 500
MAX_EDGES = 10000
CSS_URL = re.compile(r"""url\(\s*['"]?([^'")]+?)['"]?\s*\)|@import\s+['"]([^'"]+)['"]""", re.I)
FIX = {
    "missing": "检查文件名、大小写和相对路径。",
    "outside": "链接超出项目路径。请使用相对引用，例如 ./assets/logo.svg。",
    "blocked": "只允许静态资源，拒绝隐藏路径、软链接和特殊文件。",
    "external": "此资源需联网。改成本地文件，或确认来源后用 --host 逐项许可 HTTPS 域名。",
    "base": "这里不支持 base。请改用相对路径。",
    "scheme": "请使用普通相对路径或安全的 HTTPS 资源。",
    "anchor": "页面内没有此跳转目标，请核对 id。",
    "encoding": "请将页面或样式另存为 UTF-8。",
    "collision": "请统一文件名大小写，避免跨平台冲突。",
    "limit": "仅支持小型站点，缩小资源、拆分页面后再试。",
}


def css_links(text):
    for m in CSS_URL.finditer(re.sub(r"/\*.*?\*/", "", text, flags=re.S)):
        yield m[1] or m[2]


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.ids = set()
        self.base = self.style = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "base":
            self.base = True
        if tag == "style":
            self.style = True
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        for key in ("src", "href", "poster", "xlink:href"):
            if attrs.get(key):
                self.refs.append((attrs[key], tag in {"a", "area"}))
        if tag == "object" and attrs.get("data"):
            self.refs.append((attrs["data"], False))
        if attrs.get("srcset"):
            for candidate in attrs["srcset"].split(","):
                if candidate.strip():
                    self.refs.append((candidate.split()[0], False))
        self.refs.extend((r, False) for r in css_links(attrs.get("style") or ""))

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False

    def handle_data(self, data):
        if self.style:
            self.refs.extend((r, False) for r in css_links(data))


class Project:
    def __init__(self, root, project, hosts=()):
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}", project):
            raise ValueError("项目名须使用英文、数字、点、下划线或短横线。")
        self.root = Path(root).resolve(strict=True)
        self.project = project
        self.prefix = f"/{project}/"
        self.hosts = set(hosts)
        self.files = {}
        self.issues = []
        self.origins = set()
        self.ids = {}
        self.anchors = []
        self.pending = deque()
        self.seen = set()
        self.total = self.edges = 0
        self.folded = {}
        self.entries = {}

    def issue(self, code, source, path=""):
        if len(self.issues) < 100:
            self.issues.append({"code": code, "source": source, "target": path[:240], "hint": FIX[code]})

    def add(self, name, source):
        if len(self.seen) >= MAX_FILES and name not in self.seen:
            self.issue("limit", source)
            return
        parts = name.split("/")
        if (not name or any(not p or p.startswith(".") or ":" in p or "\\" in p
                            or any(ord(c) < 32 for c in p) for p in parts)
                or PurePosixPath(name).suffix[1:].lower() not in ALLOWED):
            self.issue("blocked", source, name)
            return
        if name not in self.seen:
            self.pending.append((name, source))
            self.seen.add(name)

    def link(self, source, raw, nav):
        self.edges += 1
        if self.edges > MAX_EDGES:
            if self.edges == MAX_EDGES + 1:
                self.issue("limit", source)
            return
        raw = raw.strip()
        if not raw or (raw.startswith("#") and not nav):
            return
        try:
            ref = urlsplit(raw)
            if ref.scheme or raw.startswith("//"):
                if nav and ref.scheme in {"mailto", "tel"}:
                    return
                if ref.scheme == "data" and not nav and raw.lower().startswith("data:image/"):
                    return
                if ref.scheme != "https" or not ref.hostname or ref.username or ref.password or ref.port not in (443, None):
                    self.issue("scheme", source)
                    return
                self.origins.add(ref.hostname)
                if not nav and ref.hostname not in self.hosts:
                    self.issue("external", source, ref.hostname)
                return
            # Decode first so an encoded dot segment cannot escape the site prefix.
            path = unquote(ref.path, errors="strict")
            if "\\" in path or "?" in path or "#" in path or ":" in path or path.startswith("//"):
                self.issue("blocked", source)
                return
            resolved = urljoin(self.prefix + source, path)
            if not resolved.startswith(self.prefix):
                self.issue("outside", source, path)
                return
            target = resolved[len(self.prefix):]
            if not target or target.endswith("/"):
                target += "index.html"
            if nav and ref.fragment:
                self.anchors.append((source, target, unquote(ref.fragment)))
            self.add(target, source)
        except (ValueError, UnicodeError):
            self.issue("scheme", source)

    def visit(self, name, source):
        path = self.root
        for part in name.split("/"):
            if path not in self.entries:
                self.entries[path] = {x.name for x in path.iterdir()} if path.is_dir() else set()
            if part not in self.entries[path]:
                self.issue("missing", source, name)
                return
            path = path / part
            if path.is_symlink():
                self.issue("blocked", source, name)
                return
        if not path.is_file():
            self.issue("blocked", source, name)
            return
        if name.casefold() in self.folded:
            self.issue("collision", source, name)
            return
        self.folded[name.casefold()] = name
        if self.total + path.stat().st_size > MAX_BYTES:
            self.issue("limit", source, name)
            return
        data = path.read_bytes()
        self.total += len(data)
        self.files[name] = data
        ext = path.suffix.lower()
        if ext not in {".html", ".htm", ".css"}:
            return
        if len(data) > 1024 * 1024:
            self.issue("limit", source, name)
            return
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            self.issue("encoding", name)
            return
        if ext == ".css":
            refs = [(r, False) for r in css_links(text)]
        else:
            doc = Document()
            doc.feed(text)
            doc.close()
            if doc.base:
                self.issue("base", name)
            self.ids[name] = doc.ids
            refs = doc.refs
        for raw, nav in refs:
            self.link(name, raw, nav)

    def run(self, includes=()):
        self.add("index.html", "entry")
        for name in includes:
            self.add(name, "include")
        while self.pending:
            name, source = self.pending.popleft()
            self.visit(name, source)
        for source, name, anchor in self.anchors:
            if name in self.ids and anchor not in self.ids[name]:
                self.issue("anchor", source, name + "#" + anchor)
        return {
            "version": 1, "status": "blocked" if self.issues else "review",
            "project": self.project, "prefix": self.prefix,
            "bytes": self.total, "origins": sorted(self.origins), "issues": self.issues,
            "files": [{"path": name, "size": len(value), "sha256": hashlib.sha256(value).hexdigest()}
                      for name, value in sorted(self.files.items())],
        }


def report_html(report):
    blocked = report["status"] == "blocked"
    rows = "".join(
        f'<li><b>{escape(i["source"])}</b> → {escape(i["target"])}<p>{i["hint"]}</p></li>'
        for i in report["issues"])
    files = "".join(f'<li>{escape(f["path"])} <small>{f["size"]:,} B</small></li>' for f in report["files"])
    host = escape(", ".join(report["origins"])) or "无"
    headline = "请先修复引用" if blocked else "等待人工确认"
    action = "未生成发布目录。" if blocked else "请核对下方的公开文件、联系方式和外部请求。尚未上线。"
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>发布前核对 · {report['project']}</title>
<style>body{{background:#f4f3ec;color:#182d32;max-width:670px;margin:7vh auto;padding:0 5%;font:16px/1.6 system-ui;overflow-wrap:anywhere}}
h1{{font-size:clamp(32px,6vw,48px);margin:12px 0;letter-spacing:-.03em}}strong,small{{color:#27675c}}
ul{{padding:0}}li{{list-style:none;padding:12px 0;border-bottom:1px solid #cbd0ca}}
li p{{color:#90391d;margin:5px 0}}small{{float:right}}h2{{font-size:18px;margin-top:2em}}</style>
<strong>LOCAL PREFLIGHT　/　{report['prefix']}</strong><h1>{headline}</h1><p>{action}</p>
<ul>{rows}</ul><h2>静态引用 · {len(report['files'])} 个文件 / {report['bytes']:,} B</h2><ul>{files}</ul>
<h2>外部域名（包括跳转）</h2><p>{host}</p><p>不执行 JS，不验证外链、隐私内容、动态依赖或 GitHub 的实际部署状态。</p></html>"""


def write_review(out, project, result):
    out = out.resolve()
    if out.is_relative_to(project.root):
        raise ValueError("报告请保存在源站目录之外。")
    out.mkdir(mode=0o700)
    if not project.issues:
        site = out / "preview" / project.project
        for name, data in project.files.items():
            path = site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    (out / "manifest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    (out / "review.html").write_text(report_html(result), encoding="utf8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("site", type=Path)
    p.add_argument("--project", required=True, help="Repository name for /project/ URLs")
    p.add_argument("--host", action="append", default=[], help="Allow this HTTPS asset host (repeatable)")
    p.add_argument("--include", action="append", default=[], help="Additional relative static asset (repeatable)")
    p.add_argument("--out", type=Path, help="New sibling folder for your review packet")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        project = Project(args.site, args.project, args.host)
        result = project.run(args.include)
        if args.out:
            write_review(args.out, project, result)
    except (OSError, ValueError, AssertionError) as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"{result['prefix']}  {len(result['files'])} files · {result['bytes']:,} B · {result['status']}")
        for i in result["issues"]:
            print(f"{i['source']} → {i['target']}: {i['hint']}")
        if result["origins"]:
            print("外部域名：", ", ".join(result["origins"]))
        print("未发布。请人工检查所有公开内容和动态请求。")
    return 1 if project.issues else 0


if __name__ == "__main__":
    sys.exit(main())
