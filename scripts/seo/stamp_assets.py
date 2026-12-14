#!/usr/bin/env python3
"""Stamp every local stylesheet and script link with a content hash.

Pages serve /nhid-clinical-ui.css and friends under the same URL after every
deploy, so a browser that cached last week's file can keep showing last week's
colours and fonts while the HTML is new (it happened after the Ledger rebrand,
archive §19.50). Appending ?v=<hash of the file's bytes> to each link makes a
changed file a new URL and an unchanged file keep its URL, so caching stays as
cheap as before.

Runs on the published copy only (scripts/build_pages_site.sh), like
optimize_build.py: the repository's pages keep plain links and nothing has to
be kept in sync by hand.

Usage: python3 scripts/seo/stamp_assets.py <site_dir>
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ORIGIN = "https://nhid-clinical.org"
#: href="…css" or src="…js", local only, without an existing query string.
LINK = re.compile(r'''(?P<attr>\b(?:href|src))=(?P<q>["'])(?P<url>[^"'?#]+\.(?:css|js))(?P=q)''')


def _target(site: Path, page: Path, url: str) -> Path | None:
    if url.startswith(ORIGIN + "/"):
        url = url[len(ORIGIN):]
    if url.startswith(("http://", "https://", "//", "data:")):
        return None
    path = site / url.lstrip("/") if url.startswith("/") else page.parent / url
    return path if path.is_file() else None


def stamp(site: Path) -> tuple[int, int]:
    cache: dict[Path, str] = {}
    pages = links = 0
    for page in site.rglob("*.html"):
        text = page.read_text(encoding="utf-8")

        def repl(m: re.Match) -> str:
            nonlocal links
            target = _target(site, page, m["url"])
            if target is None:
                return m.group(0)
            key = target.resolve()
            if key not in cache:
                cache[key] = hashlib.sha256(target.read_bytes()).hexdigest()[:10]
            links += 1
            return f'{m["attr"]}={m["q"]}{m["url"]}?v={cache[key]}{m["q"]}'

        new = LINK.sub(repl, text)
        if new != text:
            page.write_text(new, encoding="utf-8")
            pages += 1
    return pages, links


def main() -> int:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    pages, links = stamp(Path(sys.argv[1]))
    print(f"stamp_assets: {links} stylesheet/script links versioned across {pages} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
