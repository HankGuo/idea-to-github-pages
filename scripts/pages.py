"""Local GitHub Pages project-site preflight. Never contacts GitHub or runs a build."""
import argparse
import json
import sys
from collections import deque
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

if __package__:
    from . import packet, portable
else:
    import packet
    import portable

MAX_BYTES, MAX_FILES, MAX_EDGES = packet.MAX_BYTES, packet.MAX_FILES, packet.MAX_EDGES

FIX = {
    "empty": "入口只有空白，请检查是否选中了真正的网站目录。",
    "budget": "本地静态依赖超出设定的上限，请核对大文件。",
    "missing": "检查文件名、大小写和相对路径。",
    "outside": "链接超出项目路径。请使用相对引用，例如 ./assets/logo.svg。",
    "blocked": "只允许静态资源，拒绝隐藏路径、软链接和特殊文件。",
    "external": "此资源需联网。改成本地文件，或确认来源后用 --host 逐项许可 HTTPS 域名。",
    "base": "这里不支持 base。请改用相对路径。",
    "scheme": "请使用普通相对路径或安全的 HTTPS 资源。",
    "anchor": "页面内没有此跳转目标，请核对 id。",
    "encoding": "请将页面或样式另存为 UTF-8。",
    "collision": "请统一文件名大小写，避免跨平台冲突。",
    "portable": "未能无歧义地处理该语法。请改用普通相对路径、规范的 HTML 属性和 CSS。",
    "limit": "仅支持小型站点，缩小资源、拆分页面后再试。",
}


def css_links(text):
    for start, end in portable.css_spans(text):
        yield text[start:end]


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.manual = set()
        self.ids = set()
        self.base = self.style = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" or any(k.startswith("on") for k in attrs):
            self.manual.add("脚本行为和动态依赖")
        if tag == "form" or "formaction" in attrs:
            self.manual.add("表单跳转和数据接收方")
        if tag == "meta" and (attrs.get("http-equiv") or "").lower() == "refresh":
            self.manual.add("自动跳转目标")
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
            for start, end in portable.srcset_spans(attrs["srcset"]):
                self.refs.append((attrs["srcset"][start:end], False))
        self.refs.extend((r, False) for r in css_links(attrs.get("style") or ""))

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False

    def handle_data(self, data):
        if self.style:
            self.refs.extend((r, False) for r in css_links(data))


class Project:
    def __init__(self, root, project, hosts=(), *, relocate=False):
        if not packet.PROJECT.fullmatch(project):
            raise ValueError("项目名须使用英文、数字、点、下划线或短横线。")
        self.root = Path(root).resolve(strict=True)
        self.project = project
        self.prefix = f"/{project}/"
        self.hosts = set(hosts)
        self.relocate = relocate
        self.edits = []
        self.reverse = {}
        self.manual = {}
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
        if not packet.public_name(name):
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
            if self.relocate and path.startswith("/"):
                self.issue("portable", source, path)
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
            if not nav:
                self.reverse.setdefault(target, set()).add(source)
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
        if name == "index.html" and not text.strip():
            self.issue("empty", name)
            return
        try:
            if self.relocate:
                compiler = portable.Compiler(text, name, self.prefix, MAX_EDGES - len(self.edits))
                text, edits = compiler.compile()
                if edits:
                    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
                    emitted = text.encode(encoding)
                    self.total += len(emitted) - len(data)
                    if self.total > MAX_BYTES or len(emitted) > 1024 * 1024:
                        self.issue("limit", name)
                        return
                    self.files[name] = emitted
                    self.edits.extend(edits)
            self.references(name, text, ext)
        except (portable.Unsupported, AssertionError, UnicodeError):
            self.issue("portable", name)

    def references(self, name, text, ext):
        if ext == ".css":
            refs = [(r, False) for r in css_links(text)]
        else:
            doc = Document()
            doc.feed(text)
            doc.close()
            if doc.base:
                self.issue("base", name)
            if doc.manual:
                self.manual[name] = sorted(doc.manual)
            self.ids[name] = doc.ids
            refs = doc.refs
        for raw, nav in refs:
            self.link(name, raw, nav)

    def run(self, includes=(), *, previous=None, page_kib=None):
        if page_kib is not None and not 1 <= page_kib <= MAX_BYTES // 1024:
            raise ValueError("每页预算须为 1 至 32768 KiB。")
        self.add("index.html", "entry")
        for name in includes:
            self.add(name, "include")
        while self.pending:
            name, source = self.pending.popleft()
            self.visit(name, source)
        for source, name, anchor in self.anchors:
            if name in self.ids and anchor not in self.ids[name]:
                self.issue("anchor", source, name + "#" + anchor)
        limits = packet.page_budgets(self.files, self.reverse, page_kib * 1024 if page_kib else None)
        for row in limits:
            if row["over"]:
                self.issue("budget", row["page"], f"{row['bytes']:,} B")
        result = {
            "page_kib":page_kib, "footprint":limits, "manual":self.manual,
            "version": 2, "mode": "portable" if self.relocate else "strict", "edits": self.edits,
            "status": "blocked" if self.issues else "review",
            "project": self.project, "prefix": self.prefix,
            "bytes": self.total, "origins": sorted(self.origins), "issues": self.issues,
            "files": [{"path": name, "size": len(value), "sha256": packet.sha(value)}
                      for name, value in sorted(self.files.items())],
        }
        if not self.issues:
            result["fingerprint"] = packet.fingerprint(self.project, result["files"])
            if previous is not None:
                result["delta"] = packet.compare(result, previous, self.reverse)
        return result


def differences(delta):
    panels = []
    for key, label in [("review_pages", "建议重点复测"), ("added", "新增"), ("changed", "内容变化"), ("removed", "不再打包")]:
        names = delta[key]
        cells = "".join(f"<li>{escape(name)}</li>" for name in names)
        default = " open" if key == "review_pages" and names else ""
        panels.append(f"<details{default}><summary>{label} · {len(names)}</summary><ul>{cells}</ul></details>")
    return f"""<section><h2>和上次相比 · {delta['byte_delta']:+,} B</h2>
<p>基于 {delta['base'][:12]}。复测名单沿静态资源反向追溯；不推断页面跳转、脚本或服务端行为。</p>
{''.join(panels)}</section>"""


def report_html(report):
    blocked = report["status"] == "blocked"
    rows = "".join(
        f'<li><b>{escape(i["source"])}</b> → {escape(i["target"])}<p>{i["hint"]}</p></li>'
        for i in report["issues"])
    files = "".join(f'<li><small>{f["size"]:,} B</small>{escape(f["path"])}</li>' for f in report["files"])
    host = escape(", ".join(report["origins"])) or "无"
    headline = "请先修复引用" if blocked else "等待人工确认"
    action = "未生成发布目录。以下是部分分析结果，不能打包。" if blocked else "核对所有拟公开文件、联系方式和外部请求。尚未上线。"
    edits = report["edits"]
    changes = "".join(f'<li><b>{escape(r["source"])} : {r["line"]}</b><br>'
                      f'<code>{escape(r["from"])}</code> → <code>{escape(r["to"])}</code></li>'
                      for r in edits[:100])
    portable_note = ""
    if report["mode"] == "portable":
        portable_note = f"""<section><h2>候选路径改写 · {len(edits)} 处</h2>
<p>把根路径视为当前站点内容。请检查目标是否本应属于其他站点。源文件不变。
此处最多列 100 条，完整列表见 manifest.json；长路径截断，省略查询和片段。</p>
<details><summary>查看路径和行号</summary><ul>{changes}</ul></details></section>"""
    delta = differences(report["delta"]) if "delta" in report else ""
    version = "" if blocked else f"""<aside><b>打包前，核对这份公开清单</b>
<p>仅在确认内容后，把下方完整指纹传给 bundle.py 的 --expect。它只做版本匹配，不是签名。</p>
<code id="fingerprint">{report['fingerprint']}</code></aside>"""
    budget = str(report["page_kib"]) + " KiB / 页" if report["page_kib"] else "未设置上限"
    footprint = "".join(
        f'<li><b>{escape(r["page"])}</b> · {r["bytes"]:,} B {"· 超出" if r["over"] else ""}<br>'
        f'{r["files"]} 个文件，最大：{escape(r["largest"])} ({r["largest_bytes"]:,} B)</li>'
        for r in report["footprint"])
    checks = "".join(f'<li>{escape(page)}：{"、".join(items)}</li>' for page, items in report["manual"].items())
    manual = f"<section><h2>另需手动测试</h2><ul>{checks}</ul></section>" if checks else ""
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>发布前核对 · {escape(report['project'])}</title>
<style>*{{box-sizing:border-box}}body{{background:#f3f4ee;color:#142944;max-width:740px;margin:5vh auto;padding:0 5%;
font:16px/1.65 system-ui;overflow-wrap:anywhere}}header{{border-top:5px solid #142944;padding:22px 0}}
h1{{font-size:clamp(32px,6vw,50px);margin:10px 0;letter-spacing:-.04em}}strong,small{{color:#16675d}}
ul,h2,p{{padding:0;margin:0}}p{{font-size:14px;line-height:1.7;margin:8px 0;color:#445973}}
li{{list-style:none;padding:10px 0;border-bottom:1px solid #dce2e6}}li p{{color:#963018}}small{{float:right;margin-left:6px}}
h2{{font-size:19px}}section,aside{{padding:20px;border-radius:8px;background:white;margin:0 auto 18px}}
aside{{background:#142944;color:white}}aside p{{color:#e2edf9}}aside code{{display:block;color:#a5edcf;user-select:all}}
summary{{cursor:pointer;padding:10px 0;color:#105751;font-weight:600}}details+details{{border-top:1px solid #dce2e6}}
code{{font-family:ui-monospace,monospace;font-size:14px}}@media print{{section,aside{{break-inside:avoid}}}}</style>
<header><strong>LOCAL REVIEW　/　{escape(report['prefix'])}</strong><h1>{headline}</h1><p>{action}</p><ul>{rows}</ul></header>
{delta}{portable_note}{manual}<section><h2>每页本地依赖 · {budget}</h2>
<p>按未压缩文件去重计算，包含候选图片，不含普通跳转、外部请求与动态资源。不是实测流量或加载速度。</p><ul>{footprint}</ul></section>
<section><h2>静态引用 · {len(report['files'])} 个文件 / {report['bytes']:,} B</h2><ul>{files}</ul></section>
<section><h2>外部域名（包括跳转）</h2><p>{host}</p><p>不执行 JS，不验证外链、隐私内容、动态依赖或 GitHub 的实际部署状态。</p></section>
{version}</html>"""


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
    p.add_argument("--portable", action="store_true", help="Convert literal site-root HTML/CSS URLs in the review copy")
    p.add_argument("--page-kib", type=int, help="Block when any page exceeds this static local byte budget (KiB)")
    p.add_argument("--compare", type=Path, help="Previous v2 review manifest.json for this project")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        project = Project(args.site, args.project, args.host, relocate=args.portable)
        previous = packet.read_manifest(args.compare) if args.compare else None
        result = project.run(args.include, previous=previous, page_kib=args.page_kib)
        if args.out:
            write_review(args.out, project, result)
    except (OSError, ValueError, AssertionError, RecursionError) as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"{result['prefix']}  {len(result['files'])} files · {result['bytes']:,} B · {result['status']}")
        for i in result["issues"]:
            print(f"{i['source']} → {i['target']}: {i['hint']}")
        if result["origins"]:
            print("外部域名：", ", ".join(result["origins"]))
        if "fingerprint" in result:
            print("核对指纹：", result["fingerprint"])
            if args.portable:
                print("预览副本已改写",len(project.edits),"处路径；请先确认路径对应的公开范围。")
            if "delta" in result:
                print("重点复测：", ", ".join(result["delta"]["review_pages"]) or "未发现受影响的页面")
        print("未发布。请人工检查所有公开内容和动态请求。")
    return 1 if project.issues else 0


if __name__ == "__main__":
    sys.exit(main())
