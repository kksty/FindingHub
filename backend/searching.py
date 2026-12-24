"""Read-only matching on recorded finding text. Never resolves hosts or opens files."""

import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit, parse_qsl

EXTENDED = {"full_text", "all_terms", "any_terms", "exclude_terms", "asset", "port"}
HOST = re.compile(
    r"(?<![\w.-])(?:[a-z0-9_-]+\.)+[a-z0-9_-]+(?![a-z0-9_-]|\.[a-z0-9_-])",
    re.I | re.ASCII,
)
IP6 = re.compile(
    r"(?<![\w:])(?=[\da-f:.]{0,44}:)[\da-f:][\da-f:.]{1,44}(?![\w:])", re.I | re.ASCII
)
PORT = re.compile(
    r"(?:\bport\b|端口)\s*[:=：]?\s*(\d{1,5})\b|"
    r"(?:" + HOST.pattern + r"|\[[0-9a-f:.]+\]|\blocalhost):(\d{1,5})(?![\w:])|"
    r"\b(\d{1,5})/(?:tcp|udp)\b",
    re.I | re.ASCII,
)
URL = re.compile(r"""https?://[^\s<>"'，。]+""", re.I)
PATH = re.compile(r"""(?:^|\s|[=：:])(/(?!/)[^\s<>"'，。]+)""")
LABELS = {
    "资产": ("asset", "host", "ip", "domain", "资产", "域名", "主机"),
    "接口": ("path", "endpoint", "url", "api", "接口", "路径"),
    "参数": ("param", "params", "parameter", "parameters", "参数", "参数名"),
    "漏洞类型": ("type", "vuln_type", "category", "cwe", "漏洞类型", "类型"),
    "根因": ("root_cause", "cause", "rootcause", "根因", "成因", "漏洞成因"),
}
LABEL = re.compile(r"(?im)^\s*(?:[-*]\s*)?([\w]+)\s*[:：=]\s*([^\r\n]+)")


def values(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from values(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from values(v)
    elif obj is not None:
        yield str(obj)


def fields(f, files):
    yield f["title"]
    yield f["number"]
    yield f.get("content", "")
    yield from f.get("tags", [])
    for field in ("asset_ips", "asset_hosts", "asset_companies"):
        yield from f.get(field) or []
    yield from values(f.get("metadata"))
    ids = set(f["attachment_ids"])
    for d in f["discoveries"]:
        yield d.get("source_ref") or ""
        yield d.get("content") or ""
        ids.update(d.get("attachment_ids") or [])
    for key in ids:
        if key in files:
            yield files[key]["path"]


def hosts(text):
    for match in HOST.finditer(text):
        h = match[0].lower()
        if h.rsplit(".", 1)[1].isdigit():
            try:
                yield ipaddress.ip_address(h)
            except ValueError:
                pass
        else:
            yield h
    for match in IP6.finditer(text):
        if match[0].count(":") >= 2:
            try:
                yield ipaddress.IPv6Address(match[0])
            except ValueError:
                pass


def asset_test(raw):
    value = raw.strip().lower().rstrip(".")
    try:
        net = ipaddress.ip_network(value, strict=False)
        return lambda h: not isinstance(h, str) and h in net
    except ValueError:
        wildcard = value.startswith("*.")
        name = value.removeprefix("*.")
        if not HOST.fullmatch(name) or name.rsplit(".", 1)[1].isdigit():
            raise ValueError("asset")
        return lambda h: (
            isinstance(h, str) and (h.endswith("." + name) if wildcard else h == name)
        )


def matches_query(a, files):
    asset = asset_test(a["asset"]) if a.get("asset") else None
    port = a.get("port")
    required, any_of, excluded = (
        [x.strip().casefold() for x in a.get(k, []) if x.strip()]
        for k in ("all_terms", "any_terms", "exclude_terms")
    )
    if a.get("keyword"):
        required.append(a["keyword"].casefold())

    def matches(f):
        text = "\n".join(fields(f, files)).casefold()
        if not all(x in text for x in required) or any(x in text for x in excluded):
            return False
        if any_of and not any(x in text for x in any_of):
            return False
        if asset and not any(asset(h) for h in hosts(text)):
            return False
        if port:
            meta = f.get("metadata") or {}
            if not any(
                str(port) == x
                for key in ("port", "端口", "ports")
                for x in values(meta.get(key))
            ) and not any(
                int(m[1] or m[2] or m[3]) == port for m in PORT.finditer(text)
            ):
                return False
        return True

    return matches


def signals(f):
    """Explainable comparison hints from metadata, labeled prose and URLs."""
    text = unicodedata.normalize(
        "NFKC", "\n".join([f["title"], f.get("content", ""), *f.get("tags", [])])
    )
    result = {k: set() for k in LABELS}

    def add_path(value):
        try:
            url = urlsplit(value)
            if url.hostname:
                result["资产"].add(url.hostname.lower())
            if url.path and url.path != "/":
                result["接口"].add(url.path)
            result["参数"].update(
                k for k, _ in parse_qsl(url.query, keep_blank_values=True)
            )
        except ValueError:
            pass

    for match in URL.finditer(text):
        add_path(match[0])
    for match in PATH.finditer(text):
        add_path(match[1])
    result["资产"].update(str(h) for h in hosts(text))
    for k, v in [*(f.get("metadata") or {}).items(), *LABEL.findall(text)]:
        for kind, aliases in LABELS.items():
            if k.casefold() not in aliases:
                continue
            for x in v.keys() if kind == "参数" and isinstance(v, dict) else values(v):
                x = x.strip()
                if not x:
                    continue
                if kind == "接口":
                    add_path(x)
                elif kind == "参数":
                    result[kind].update(
                        t.split("=")[0] for t in re.split(r"[,，、&\s]+", x) if t
                    )
                else:
                    result[kind].add(" ".join(x.casefold().split()))
    return result
