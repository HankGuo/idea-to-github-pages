"""Source-span changes for small static exports, not a framework or JavaScript compiler."""
import re
from bisect import bisect_right
from html.parser import HTMLParser
from urllib.parse import unquote

# Only literal root paths can be rewritten. Characters in quoted strings and
# comments that happen to look like markup must survive byte-for-byte.
SPACE = "\t\n\f\r "
CSS_START = re.compile(r"""(/\*|["']|(?<![\w-])url\(|@import\s+(?=["']))""", re.I)
ATTR = re.compile(r"""\s+([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""")
HTML_START = re.compile(r"<[^\s/>]+")


class Unsupported(ValueError):
    pass


def spaces(text, i):
    while i < len(text) and text[i] in SPACE:
        i += 1
    return i


def quoted(text, start):
    i = start + 1
    while i < len(text):
        if text[i] == text[start]:
            return i + 1
        i += 2 if text[i] == "\\" else 1
    raise Unsupported("unclosed CSS string")


def css_spans(text):
    """Offsets of URL values, excluding quotes. Keep text outside supported forms intact."""
    i = 0
    while True:
        match = CSS_START.search(text, i)
        if not match:
            return
        kind = match[0].lower()
        if kind == "/*":
            end = text.find("*/", match.end())
            if end == -1:
                raise Unsupported("unclosed CSS comment")
            i = end + 2
        elif kind in ("'", '"'):
            i = quoted(text, match.start())
        elif kind.startswith("@import"):
            i = quoted(text, match.end())
            yield match.end() + 1, i - 1
        else:
            start = spaces(text, match.end())
            if text[start:start+1] in ("'", '"'):
                end = quoted(text, start)
                i = spaces(text, end)
                if text[i:i+1] != ")":
                    raise Unsupported("unexpected CSS url")
                yield start + 1, end - 1
            else:
                i = text.find(")", start)
                if i < 0:
                    raise Unsupported("unclosed CSS url")
                yield start, start + len(text[start:i].rstrip(SPACE))
            i += 1


def srcset_spans(text):
    """Preserve candidates, descriptors and spacing; data: URLs may themselves contain commas."""
    i = 0
    while i < len(text):
        if text[i] in SPACE + ",":
            i += 1
            continue
        start = i
        while i < len(text) and text[i] not in SPACE:
            i += 1
        value = text[start:i].rstrip(",")
        if value:
            yield start, start + len(value)
        if text[i-1] != ",":
            comma = text.find(",", i)
            i = len(text) if comma == -1 else comma + 1


class Compiler(HTMLParser):
    def __init__(self, source, name, prefix, limit):
        super().__init__()
        self.source = source
        self.name = name
        self.prefix = prefix
        self.up = "../" * name.count("/") or "./"
        self.starts = [0] + [m.end() for m in re.finditer("\n", source)]
        self.patches = []
        self.limit = limit
        self.style = False

    def patch(self, start, end):
        raw = self.source[start:end]
        value = raw.strip(SPACE)
        if not value.startswith("/") or value.startswith("//"):
            return
        if len(self.patches) >= self.limit:
            raise Unsupported("too many changes")
        before = re.split(r"[?#]", value, maxsplit=1)[0]
        cut = len(self.prefix) if before.startswith(self.prefix) else 1
        suffix = before[cut:]
        # Don't reinterpret traversal, protocol-relative or escaped separators.
        path = unquote(before, errors="strict")
        if ("\\" in path or "//" in path or ".." in path.split("/") or
                re.search("%2f", before, re.I) or len(before) > 1024):
            raise Unsupported("ambiguous root path")
        start += len(raw) - len(raw.lstrip(SPACE))
        change = {"source": self.name, "line": bisect_right(self.starts, start),
                  "from": before[:200], "to": (self.up + suffix)[:200]}
        self.patches.append((start, start + cut, change))

    def source_offset(self):
        line, column = self.getpos()
        return self.starts[line-1] + column

    def css(self, data, offset):
        for start, end in css_spans(data):
            self.patch(offset + start, offset + end)

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        offset = self.source_offset()
        i = HTML_START.match(raw).end()
        keys = set()
        for key, value in attrs:
            match = ATTR.match(raw, i)
            if not match or match[1].lower() != key or key in keys:
                raise Unsupported("nonstandard or duplicate attribute")
            i = match.end()
            keys.add(key)
            if not value:
                continue
            group = next((n for n in (2,3,4) if match[n] is not None), None)
            if group is None:
                raise Unsupported("attribute value")
            start, end = offset + match.start(group), offset + match.end(group)
            if key in ("href","src","poster","xlink:href") or (tag == "object" and key == "data"):
                self.patch(start, end)
            elif key == "srcset":
                for a, b in srcset_spans(match[group]):
                    self.patch(start + a, start + b)
            elif key == "style":
                self.css(match[group], start)
        self.style = tag == "style"

    def handle_data(self, data):
        if self.style:
            self.css(data, self.source_offset())

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False

    def compile(self):
        if self.name.lower().endswith(".css"):
            self.css(self.source, 0)
        else:
            self.feed(self.source)
            self.close()
        chunks, changes, cursor = [], [], 0
        for start, end, change in self.patches:
            chunks.extend((self.source[cursor:start], self.up))
            changes.append(change)
            cursor = end
        chunks.append(self.source[cursor:])
        return "".join(chunks), changes
