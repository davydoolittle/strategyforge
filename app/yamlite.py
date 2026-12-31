"""
StrategyForge P20.1: the small YAML subset docs/backlog.yaml is written in. The
project is stdlib only, so there is no PyYAML.

What dump() writes is plain YAML 1.2 that any YAML reader accepts:
- block mappings with bare keys;
- block sequences;
- one-line strings JSON-quoted (a YAML double-quoted string);
- multi-line strings as literal blocks (| or |-);
- null, true / false, ints, floats, [] and {}.

load() reads that back, and also the plain forms a person typing by hand tends
to use: unquoted strings, ~, flow lists of JSON values, and # comment lines.
Round trip: load(dump(x)) == x for every value dump() accepts (tested).
"""

import json
import re

_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INT = re.compile(r"^-?\d+$")
_FLOAT = re.compile(r"^-?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?$")


# ------------------------------------------------------------------ dump ---

def _literal_ok(s):
    if "\n" not in s or "\r" in s or s.endswith("\n\n"):
        return False
    lines = s.rstrip("\n").split("\n")
    first = next((ln for ln in lines if ln), "")
    return bool(first) and not first[0].isspace() and all(ln == ln.rstrip() for ln in lines)


def _scalar(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    raise TypeError(f"yamlite cannot write {type(v).__name__}")


def _lit(s, pad):
    head = "|" if s.endswith("\n") else "|-"
    return head, [(pad + ln) if ln else "" for ln in s.rstrip("\n").split("\n")]


def _dump(v, ind):
    pad = " " * ind
    out = []
    if isinstance(v, dict):
        for k, x in v.items():
            if not isinstance(k, str) or not _KEY.match(k):
                raise ValueError(f"yamlite key must be a bare word: {k!r}")
            if isinstance(x, (dict, list)) and x:
                out.append(f"{pad}{k}:")
                out += _dump(x, ind + 2)
            elif isinstance(x, (dict, list)):
                out.append(f"{pad}{k}: {'{}' if isinstance(x, dict) else '[]'}")
            elif isinstance(x, str) and _literal_ok(x):
                head, body = _lit(x, pad + "  ")
                out.append(f"{pad}{k}: {head}")
                out += body
            else:
                out.append(f"{pad}{k}: {_scalar(x)}")
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, dict) and x:
                sub = _dump(x, ind + 2)
                sub[0] = pad + "- " + sub[0][ind + 2:]
                out += sub
            elif isinstance(x, list) and x:
                out.append(f"{pad}-")
                out += _dump(x, ind + 2)
            elif isinstance(x, (dict, list)):
                out.append(f"{pad}- {'{}' if isinstance(x, dict) else '[]'}")
            elif isinstance(x, str) and _literal_ok(x):
                head, body = _lit(x, pad + "  ")
                out.append(f"{pad}- {head}")
                out += body
            else:
                out.append(f"{pad}- {_scalar(x)}")
    else:
        raise TypeError("yamlite documents are a mapping or a list at the top")
    return out


def dump(v, header=""):
    body = "\n".join(_dump(v, 0)) + "\n"
    return (header.rstrip("\n") + "\n" if header else "") + body


# ------------------------------------------------------------------ load ---

class _Parser:
    def __init__(self, text):
        self.L = text.replace("\r\n", "\n").split("\n")
        self.i = 0

    def _skip(self):
        while self.i < len(self.L):
            t = self.L[self.i].strip()
            if t and not t.startswith("#"):
                return
            self.i += 1

    def _peek(self):
        self._skip()
        if self.i >= len(self.L):
            return None
        ln = self.L[self.i]
        return len(ln) - len(ln.lstrip(" ")), ln.strip()

    @staticmethod
    def _is_item(t):
        return t == "-" or t.startswith("- ")

    def block(self):
        p = self._peek()
        if p is None:
            return None
        return self.seq(p[0]) if self._is_item(p[1]) else self.mapping(p[0])

    def seq(self, d):
        out = []
        while True:
            p = self._peek()
            if p is None or p[0] < d or not self._is_item(p[1]):
                break
            if p[0] > d:
                raise ValueError(f"line {self.i + 1}: bad indent")
            rest = self.L[self.i][d + 1:].strip()
            if not rest:
                self.i += 1
                out.append(self.block())
            elif self._key_split(rest):
                self.L[self.i] = " " * (d + 2) + rest       # '- k: v' is a mapping at d + 2
                out.append(self.mapping(d + 2))
            else:
                self.i += 1
                out.append(self.value(rest, d))
        return out

    @staticmethod
    def _key_split(t):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):(\s|$)", t)
        return (m.group(1), t[m.end():].strip()) if m else None

    def mapping(self, d):
        out = {}
        while True:
            p = self._peek()
            if p is None or p[0] < d or (p[0] == d and self._is_item(p[1])):
                break
            if p[0] > d:
                raise ValueError(f"line {self.i + 1}: bad indent")
            ks = self._key_split(p[1])
            if not ks:
                raise ValueError(f"line {self.i + 1}: expected 'key: value': {p[1][:60]!r}")
            k, rest = ks
            self.i += 1
            if rest:
                out[k] = self.value(rest, d)
            else:
                n = self._peek()
                out[k] = self.block() if n and (n[0] > d or (n[0] == d and self._is_item(n[1]))) else None
        return out

    def literal(self, head, d):
        lines = []
        while self.i < len(self.L):
            ln = self.L[self.i]
            if ln.strip() and len(ln) - len(ln.lstrip(" ")) <= d:
                break
            lines.append(ln)
            self.i += 1
        while lines and not lines[-1].strip():
            lines.pop()
        nonblank = [ln for ln in lines if ln.strip()]
        ind = min(len(ln) - len(ln.lstrip(" ")) for ln in nonblank) if nonblank else 0
        s = "\n".join(ln[ind:] if ln.strip() else "" for ln in lines)
        return s + "\n" if head == "|" and s else s

    def value(self, t, d):
        if t in ("|", "|-"):
            return self.literal(t, d)
        if t in ("null", "~"):
            return None
        if t in ("true", "false"):
            return t == "true"
        if t == "[]":
            return []
        if t == "{}":
            return {}
        if t.startswith('"'):
            return json.loads(t)
        if t.startswith("["):
            try:
                return json.loads(t)
            except ValueError:
                return [x.strip() for x in t[1:-1].split(",") if x.strip()]
        if _INT.match(t):
            return int(t)
        if _FLOAT.match(t):
            return float(t)
        if t.startswith("'") and t.endswith("'"):
            return t[1:-1].replace("''", "'")
        return t


def load(text):
    return _Parser(text).block()
