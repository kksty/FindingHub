"""Collect local Markdown image references without rendering or fetching URLs."""

import re
from urllib.parse import unquote, urlsplit
from markdown_it import MarkdownIt

parser = MarkdownIt("commonmark", {"html": False})
# Some exports use unquoted spaces even though CommonMark needs angle brackets.
loose = re.compile(r"!\[[^\]\n]*\]\(([^()\n]+)\)")


def images(text):
    refs = set()
    for block in parser.parse(text):
        for token in block.children or []:
            if token.type == "image":
                refs.add(token.attrGet("src") or "")
            elif token.type == "text":
                refs.update(loose.findall(token.content))
    paths = set()
    for ref in refs:
        try:
            parts = urlsplit(ref.strip())
        except ValueError:
            continue
        if parts.scheme or parts.netloc or not parts.path:
            continue
        path = unquote(parts.path)
        while path.startswith("./"):
            path = path[2:]
        if path:
            paths.add(path)
    return paths
