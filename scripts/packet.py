"""Describe and verify the exact public subset. Never run site code or contact a host."""
from collections import deque
import hashlib
import json
from pathlib import PurePosixPath
import re

ALLOWED = set("html htm js mjs css svg png jpg jpeg gif webp avif ico woff woff2 ttf mp3 ogg mp4 webm vtt webmanifest".split())
PROJECT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}")
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 500
MAX_EDGES = 10000


def public_name(name):
    return (isinstance(name,str) and 0 < len(name) <= 1024 and
            all(part and not part.startswith(".") and not re.search(r'[\x00-\x1f:\\?#]',part)
                for part in name.split("/")) and
            PurePosixPath(name).suffix[1:].lower() in ALLOWED)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(project, files):
    descriptor = {"project":project, "files":files, "format":"pages-tree-v1"}
    return sha(json.dumps(descriptor, sort_keys=True, separators=(",", ":")).encode("ascii"))


def read_manifest(file):
    if file.is_symlink() or not file.is_file() or file.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("请选择本地预检生成的 manifest.json。")
    data = json.loads(file.read_text(encoding="utf-8"))
    if (not isinstance(data,dict) or data.get("status") != "review" or data.get("issues") != [] or
            not isinstance(data.get("project"),str) or not PROJECT.fullmatch(data["project"]) or
            not isinstance(data.get("files"),list) or not 0 < len(data["files"]) <= MAX_FILES):
        raise ValueError("清单无效或此前检查未通过，请重新预检。")
    seen = set()
    total = 0
    for item in data["files"]:
        if (not isinstance(item,dict) or set(item) != {"path","sha256","size"} or
                not public_name(item["path"]) or item["path"].casefold() in seen or
                type(item["size"]) is not int or item["size"] < 0 or
                not isinstance(item["sha256"],str) or not re.fullmatch("[0-9a-f]{64}",item["sha256"])):
            raise ValueError("清单内文件条目不完整或重名。")
        seen.add(item["path"].casefold())
        total += item["size"]
    if (not any(item["path"] == "index.html" for item in data["files"]) or total > MAX_BYTES or
            total != data.get("bytes") or data.get("fingerprint") != fingerprint(data["project"],data["files"])):
        raise ValueError("清单内容与版本指纹不符，请重新预检。")
    return data


def compare(current, previous, reverse):
    if current["project"] != previous["project"]:
        raise ValueError("请使用同一项目的历史清单。")
    old = {f["path"]:f["sha256"] for f in previous["files"]}
    new = {f["path"]:f["sha256"] for f in current["files"]}
    added, removed = sorted(new.keys()-old.keys()), sorted(old.keys()-new.keys())
    changed = sorted(path for path in old.keys() & new.keys() if old[path] != new[path])
    # Track dependencies, not navigation: a change to a linked page doesn't mean all pages changed.
    pending = deque(added + changed)
    affected = set(pending)
    while pending:
        for user in reverse.get(pending.popleft(), ()):
            if user not in affected:
                affected.add(user)
                pending.append(user)
    return {"base":previous["fingerprint"], "added":added, "changed":changed, "removed":removed,
            "review_pages":sorted(name for name in affected if name.lower().endswith((".htm",".html"))),
            "byte_delta":current["bytes"]-previous["bytes"]}


def page_budgets(files, reverse, limit):
    """Deduplicate reachable asset bytes per page, never count ordinary navigation."""
    dependencies = {}
    for target, sources in reverse.items():
        for source in sources:
            if target in files:
                dependencies.setdefault(source, set()).add(target)
    pages = []
    for page in files:
        if not page.lower().endswith((".htm", ".html")):
            continue
        seen = {page}
        queue = [page]
        while queue:
            for name in dependencies.get(queue.pop(), ()):
                if name not in seen:
                    queue.append(name)
                    seen.add(name)
        size = sum(len(files[name]) for name in seen)
        largest = min(seen, key=lambda name: (-len(files[name]), name))
        pages.append({"page":page, "bytes":size, "files":len(seen),
                      "largest":largest, "largest_bytes":len(files[largest]),
                      "over":limit is not None and size > limit})
    return sorted(pages, key=lambda row: (-row["bytes"], row["page"]))
