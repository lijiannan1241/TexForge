#!/usr/bin/env python3
"""Generate static Atom feeds from sitemap.xml + local article HTML."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://texforge-4tg.pages.dev"
MAX = 50


def meta(blob: str, pattern: str) -> str:
    m = re.search(pattern, blob, re.I | re.S)
    return html.unescape(m.group(1)).strip() if m else ""


def rfc3339(value: str) -> str:
    if not value:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def collect() -> list[dict]:
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
    out = []
    for url in urls:
        path = url.split("pages.dev")[-1]
        m = re.fullmatch(r"/(en|zh)/blog/([a-z0-9-]+)/?", path)
        if not m:
            continue
        lang, slug = m.groups()
        f = ROOT / lang / "blog" / f"{slug}.html"
        if not f.exists():
            raise SystemExit(f"no local file for {url}")
        blob = f.read_text(encoding="utf-8")
        title = meta(blob, r"<title>(.*?)</title>")
        title = re.sub(r"\s*\|\s*TexForge (?:Blog|博客)\s*$", "", title)
        out.append(dict(
            url=url,
            lang=lang,
            title=title,
            desc=meta(blob, r'<meta\s+name="description"\s+content="(.*?)"'),
            date=meta(blob, r'<meta\s+property="article:published_time"\s+content="(.*?)"'),
        ))
    return out


def render(lang: str, rows: list[dict]) -> str:
    zh = lang == "zh"
    self_url = f"{BASE}/zh/feed.xml" if zh else f"{BASE}/feed.xml"
    home = f"{BASE}/zh/" if zh else f"{BASE}/en/"
    atom_lang = "zh-Hans" if zh else "en"
    title = "TexForge 中文 — 批处理与图集打包指南" if zh else "TexForge — batch image and atlas guides"
    subtitle = (
        "批量图像处理、纹理图集打包、引擎导出与 CLI 自动化的实战指南。"
        if zh else
        "Hands-on guides for batch image processing, texture atlas packing, engine export and CLI automation."
    )
    rights = (
        "© TexForge。文章可引用，请注明出处并附原文链接。"
        if zh else
        "Copyright TexForge. Article text may be quoted with attribution and a link."
    )
    esc = lambda s: html.escape(s, quote=True)
    out = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f'<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{atom_lang}">',
        f'  <link href="{self_url}" rel="self" type="application/atom+xml" />',
        f'  <link href="{home}" rel="alternate" type="text/html" hreflang="{atom_lang}" />',
        f'  <id>{self_url}</id>',
        f'  <title type="text">{esc(title)}</title>',
        f'  <subtitle type="text">{esc(subtitle)}</subtitle>',
        f'  <updated>{rfc3339(rows[0]["date"]) if rows else rfc3339("")}</updated>',
        '  <author><name>TexForge</name><uri>https://texforge-4tg.pages.dev/</uri></author>',
        f'  <rights type="text">{esc(rights)}</rights>',
    ]
    for r in rows[:MAX]:
        stamp = rfc3339(r["date"])
        out += [
            '  <entry>',
            f'    <title type="text">{esc(r["title"])}</title>',
            f'    <link href="{r["url"]}" rel="alternate" type="text/html" />',
            f'    <id>{r["url"]}</id>',
            f'    <published>{stamp}</published>',
            f'    <updated>{stamp}</updated>',
            '    <author><name>TexForge</name></author>',
            f'    <summary type="text">{esc(r["desc"])}</summary>',
            '  </entry>',
        ]
    out.append('</feed>')
    return "\n".join(out) + "\n"


def inject_discovery() -> None:
    """Add feed autodiscovery to the language home pages and blog indexes."""
    targets = {
        "index.html": "en", "en/index.html": "en", "en/blog/index.html": "en",
        "zh/index.html": "zh", "zh/blog/index.html": "zh",
    }
    for rel, lang in targets.items():
        f = ROOT / rel
        if not f.exists():
            continue
        blob = f.read_text(encoding="utf-8")
        if 'application/atom+xml' in blob:
            continue
        url = f"{BASE}/zh/feed.xml" if lang == "zh" else f"{BASE}/feed.xml"
        tag = f'  <link rel="alternate" type="application/atom+xml" href="{url}" title="TexForge RSS">\n'
        if "</head>" not in blob:
            continue
        f.write_text(blob.replace("</head>", tag + "</head>", 1), encoding="utf-8")


def main() -> None:
    rows = collect()
    for lang in ("en", "zh"):
        subset = sorted((r for r in rows if r["lang"] == lang), key=lambda r: r["date"], reverse=True)
        path = ROOT / ("feed.xml" if lang == "en" else "zh/feed.xml")
        path.parent.mkdir(parents=True, exist_ok=True)
        new = render(lang, subset)
        if not path.exists() or path.read_text(encoding="utf-8") != new:
            path.write_text(new, encoding="utf-8")
        print(f"{path.relative_to(ROOT)}: {len(subset)} entries")
    inject_discovery()


if __name__ == "__main__":
    main()
