#!/usr/bin/env python3
"""Regenerate the article index in llms.txt from sitemap.xml + local HTML.

The prose sections of llms.txt are hand-written. Only the block between the
two markers below is machine-generated, so this script is idempotent and
never touches the product facts, FAQ or citation guidance.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LLMS = ROOT / "llms.txt"
SITEMAP = ROOT / "sitemap.xml"
BASE = "https://texforge-4tg.pages.dev"
START = "<!-- BEGIN AUTO-GENERATED ARTICLE INDEX -->"
END = "<!-- END AUTO-GENERATED ARTICLE INDEX -->"
HEADING = "## In-depth guides"


def meta(blob: str, pattern: str) -> str:
    m = re.search(pattern, blob, re.I | re.S)
    return html.unescape(m.group(1)).strip() if m else ""


def collect() -> list[tuple[str, str, str, str, str]]:
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", SITEMAP.read_text(encoding="utf-8"))
    out = []
    for url in urls:
        path = url.split("pages.dev")[-1]
        m = re.fullmatch(r"/(en|zh)/blog/([a-z0-9-]+)/?", path)
        if not m:
            continue
        lang, slug = m.groups()
        f = ROOT / lang / "blog" / f"{slug}.html"
        if not f.exists():
            raise SystemExit(f"sitemap URL has no local file: {url} -> {f}")
        blob = f.read_text(encoding="utf-8")
        title = meta(blob, r"<title>(.*?)</title>")
        title = re.sub(r"\s*\|\s*TexForge (?:Blog|博客)\s*$", "", title)
        desc = meta(blob, r'<meta\s+name="description"\s+content="(.*?)"')
        date = meta(blob, r'<meta\s+property="article:published_time"\s+content="(.*?)"')
        out.append((url, lang, title, desc, date))
    return out


def main() -> None:
    text = LLMS.read_text(encoding="utf-8")
    rows = collect()
    en = [r for r in rows if r[1] == "en"]
    zh = [r for r in rows if r[1] == "zh"]
    lines = [START, "", "All articles in the sitemap, newest first within each language.", ""]
    lines.append("### English")
    lines.append("")
    for url, _, title, desc, date in sorted(en, key=lambda r: r[4], reverse=True):
        lines.append(f"- [{title}]({url}) — {desc} ({date})" if desc else f"- [{title}]({url}) ({date})")
    lines += ["", "### 中文", ""]
    for url, _, title, desc, date in sorted(zh, key=lambda r: r[4], reverse=True):
        lines.append(f"- [{title}]({url}) — {desc} ({date})" if desc else f"- [{title}]({url}) ({date})")
    lines += ["", END]

    if START in text and END in text:
        before, rest = text.split(START, 1)
        _, after = rest.split(END, 1)
        result = before + "\n".join(lines) + after
    else:
        m = re.search(rf"^{re.escape(HEADING)}\s*$", text, re.M)
        if not m:
            raise SystemExit(f"heading not found: {HEADING}")
        nxt = re.search(r"^## ", text[m.end():], re.M)
        end = m.end() + nxt.start() if nxt else len(text)
        result = text[:m.end()] + "\n" + "\n".join(lines) + "\n\n" + text[end:].lstrip("\n")

    LLMS.write_text(result, encoding="utf-8")
    print(f"llms.txt: {len(rows)} articles ({len(en)} EN / {len(zh)} ZH)")


if __name__ == "__main__":
    main()
