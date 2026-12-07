# -*- coding: utf-8 -*-
"""把新增文章渲染成页面，并同步更新博客索引、sitemap 与 llms.txt。

为什么不用 tools/gen_site.py：那个脚本头部已标注 STALE，跑一遍会把
privacy / alternatives / pricing 页与 canonical 修正一起抹掉。所以这里走增量：
以一篇已上线的文章页为骨架（保证页头、导航、页脚、beacon 与线上完全一致），
只替换标题、描述、结构化数据、正文与上下篇导航。

用法：
  python tools/gen_posts.py            # 写入全部新增文章
  python tools/gen_posts.py --check    # 只校验，不写盘
"""
from __future__ import annotations

import argparse
import html
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import posts_a  # noqa: E402
import posts_b  # noqa: E402
import posts_c  # noqa: E402

BASE = "https://texforge-4tg.pages.dev"
TEMPLATE_SLUG = "texture-atlas-packing"
NEWEST_OLD = "mobile-texture-memory-budget"   # 现存最新一篇，用来给新增组收尾

POSTS = posts_a.POSTS + posts_b.POSTS + posts_c.POSTS
SLUGS = [p["slug"] for p in POSTS]
NUM_WORDS = {22: "Twenty-two", 23: "Twenty-three", 24: "Twenty-four"}


# ---------------------------------------------------------------- 工具
def esc(text: str) -> str:
    return html.escape(text, quote=False)


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()[:33]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"not a png: {path}")
    return struct.unpack(">II", data[16:24])


def read_time(post: dict, lang: str) -> int:
    body = post["body_zh"] if lang == "zh" else post["body_en"]
    chars = 0
    for kind, val in body:
        if isinstance(val, str):
            chars += len(val)
        elif isinstance(val, list):
            chars += sum(len(x) for x in val)
        elif isinstance(val, dict):
            chars += len(val.get("caption_zh", "")) + len(val.get("caption_en", ""))
    if lang == "zh":
        return max(3, round(chars / 420))
    return max(3, round(chars / 1100))


# ---------------------------------------------------------------- 正文
def render_body(post: dict, lang: str) -> str:
    out: list[str] = []
    for kind, val in post["body_zh" if lang == "zh" else "body_en"]:
        if kind == "p":
            out.append(f"<p>{esc(val)}</p>")
        elif kind == "h2":
            out.append(f"<h2>{esc(val)}</h2>")
        elif kind == "h3":
            out.append(f"<h3>{esc(val)}</h3>")
        elif kind == "ul":
            out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in val) + "</ul>")
        elif kind == "ol":
            out.append("<ol>" + "".join(f"<li>{esc(x)}</li>" for x in val) + "</ol>")
        elif kind == "pre":
            out.append(f"<pre><code>{html.escape(val)}</code></pre>")
        elif kind == "blockquote":
            out.append(f"<blockquote>{esc(val)}</blockquote>")
        elif kind == "figure":
            src = f"../../assets/img/blog/{val['slug']}-{lang}.png"
            path = ROOT / src.replace("../../", "")
            w, h = png_size(path)
            cap = val["caption_zh"] if lang == "zh" else val["caption_en"]
            out.append(
                f'<figure class="post-figure">'
                f'<img src="{src}" alt="{html.escape(val["alt"], quote=True)}" '
                f'width="{w}" height="{h}" loading="lazy" decoding="async">'
                f"<figcaption>{esc(cap)}</figcaption></figure>"
            )
        elif kind == "video":
            src = f"../../assets/video/blog/{val['slug']}-{lang}.mp4"
            poster = f"../../assets/video/blog/{val['slug']}-{lang}-poster.jpg"
            cap = val["caption_zh"] if lang == "zh" else val["caption_en"]
            out.append(
                f'<figure class="post-video">'
                f'<video controls preload="metadata" playsinline width="1280" height="720" '
                f'poster="{poster}"><source src="{src}" type="video/mp4"></video>'
                f"<figcaption>{esc(cap)}</figcaption></figure>"
            )
        else:
            raise ValueError(f"{post['slug']}: unknown block {kind}")
    return "\n".join(out)


# ---------------------------------------------------------------- 单篇
def render_post(post: dict, idx: int, lang: str) -> str:
    zh = lang == "zh"
    tpl_path = ROOT / lang / "blog" / f"{TEMPLATE_SLUG}.html"
    tpl = tpl_path.read_text(encoding="utf-8").replace(TEMPLATE_SLUG, post["slug"])

    title = post["title_zh"] if zh else post["title_en"]
    desc = post["desc_zh"] if zh else post["desc_en"]
    tag = post["tag_zh"] if zh else post["tag_en"]
    takes = post["take_zh"] if zh else post["take_en"]
    date = post["date"]
    url = f"{BASE}/{lang}/blog/{post['slug']}"
    minutes = read_time(post, lang)
    rt = f"{minutes} 分钟阅读" if zh else f"{minutes} min read"
    full_title = f"{title} | TexForge 博客" if zh else f"{title} | TexForge Blog"
    fig_rel = f"assets/img/blog/{post['slug']}-{lang}.png"
    fig_w, fig_h = png_size(ROOT / fig_rel)
    fig_url = f"{BASE}/{fig_rel}"

    head_end = tpl.index('<div class="page-head">')
    tail_start = tpl.index('<div class="store-cta">')
    head, tail = tpl[:head_end], tpl[tail_start:]

    def sub(pattern: str, repl: str, text: str) -> str:
        new, n = re.subn(pattern, lambda _m: repl, text, count=1, flags=re.S)
        if n != 1:
            raise SystemExit(f"{post['slug']}: pattern not found: {pattern[:60]}")
        return new

    q = lambda s: html.escape(s, quote=True)  # noqa: E731

    head = sub(r"<title>.*?</title>", f"<title>{esc(full_title)}</title>", head)
    head = sub(r'<meta name="description" content=".*?">',
               f'<meta name="description" content="{q(desc)}">', head)
    head = sub(r'<meta name="keywords" content=".*?">',
               f'<meta name="keywords" content="{q(tag)}, TexForge, batch image processing, texture atlas">', head)
    head = sub(r'<link rel="canonical" href="[^"]*">',
               f'<link rel="canonical" href="{url}">', head)
    head = sub(r'<link rel="alternate" hreflang="zh-Hans" href="[^"]*">',
               f'<link rel="alternate" hreflang="zh-Hans" href="{BASE}/zh/blog/{post["slug"]}">', head)
    head = sub(r'<link rel="alternate" hreflang="en" href="[^"]*">',
               f'<link rel="alternate" hreflang="en" href="{BASE}/en/blog/{post["slug"]}">', head)
    head = sub(r'<meta property="og:title" content=".*?">',
               f'<meta property="og:title" content="{q(full_title)}">', head)
    head = sub(r'<meta property="og:description" content=".*?">',
               f'<meta property="og:description" content="{q(desc)}">', head)
    head = sub(r'<meta property="og:url" content="[^"]*">',
               f'<meta property="og:url" content="{url}">', head)
    head = sub(r'<meta property="og:image" content="[^"]*">',
               f'<meta property="og:image" content="{fig_url}">', head)
    head = sub(r'<meta property="og:image:width" content="\d+">',
               f'<meta property="og:image:width" content="{fig_w}">', head)
    head = sub(r'<meta property="og:image:height" content="\d+">',
               f'<meta property="og:image:height" content="{fig_h}">', head)
    head = sub(r'<meta property="article:published_time" content="[^"]*">',
               f'<meta property="article:published_time" content="{date}">', head)
    head = sub(r'<meta name="twitter:title" content=".*?">',
               f'<meta name="twitter:title" content="{q(full_title)}">', head)
    head = sub(r'<meta name="twitter:description" content=".*?">',
               f'<meta name="twitter:description" content="{q(desc)}">', head)
    head = sub(r'<meta name="twitter:image" content="[^"]*">',
               f'<meta name="twitter:image" content="{fig_url}">', head)

    ld_post = {
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": title, "description": desc,
        "datePublished": date, "dateModified": date,
        "inLanguage": "zh-CN" if zh else "en",
        "author": {"@type": "Organization", "name": "TexForge",
                   "sameAs": ["https://github.com/lijiannan1241/TexForge",
                              "https://apps.microsoft.com/detail/9p7wpkn0t5cn"],
                   "url": f"{BASE}/{lang}/"},
        "publisher": {"@type": "Organization", "name": "TexForge",
                      "sameAs": ["https://github.com/lijiannan1241/TexForge",
                                 "https://apps.microsoft.com/detail/9p7wpkn0t5cn"],
                      "logo": {"@type": "ImageObject", "url": f"{BASE}/assets/img/icon-1024.png"}},
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "image": fig_url,
        "keywords": [tag, "TexForge", "batch image processing", "texture atlas"],
    }
    ld_crumb = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{BASE}/{lang}/"},
            {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{BASE}/{lang}/blog/"},
            {"@type": "ListItem", "position": 3, "name": title, "item": url},
        ],
    }
    dump = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    blocks = re.findall(r'<script type="application/ld\+json">.*?</script>', head, re.S)
    if len(blocks) != 2:
        raise SystemExit(f"{post['slug']}: expected 2 JSON-LD blocks, found {len(blocks)}")
    head = head.replace(blocks[0], f'<script type="application/ld+json">{dump(ld_post)}</script>', 1)
    head = head.replace(blocks[1], f'<script type="application/ld+json">{dump(ld_crumb)}</script>', 1)

    # 上下篇：列表按「新→旧」排列，prev 指向更旧，next 指向更新
    nav: list[str] = []
    older = POSTS[idx + 1]["slug"] if idx + 1 < len(POSTS) else NEWEST_OLD
    older_title = (POSTS[idx + 1]["title_zh"] if zh else POSTS[idx + 1]["title_en"]) if idx + 1 < len(POSTS) else None
    if older_title is None:
        # 收尾接回现存最新一篇，标题从它自己的页面读
        old_html = (ROOT / lang / "blog" / f"{NEWEST_OLD}.html").read_text(encoding="utf-8")
        m = re.search(r"<h1>(.*?)</h1>", old_html, re.S)
        older_title = re.sub(r"<[^>]+>", "", m.group(1)).strip()
    nav.append(f'<a class="prev" href="{older}.html">← {esc(older_title)}</a>')
    if idx > 0:
        newer = POSTS[idx - 1]
        newer_title = newer["title_zh"] if zh else newer["title_en"]
        nav.append(f'<a class="next" href="{newer["slug"]}.html">{esc(newer_title)} →</a>')

    take_title = "核心要点" if zh else "Key takeaways"
    crumb_home = "首页" if zh else "Home"
    mid = f"""<div class="page-head"><div class="container">
  <div class="crumbs"><a href="../index.html">{crumb_home}</a> / <a href="index.html">Blog</a> / {esc(tag)}</div>
  <h1>{esc(title)}</h1>
  <p>{esc(desc)}</p>
  <div class="article-meta" style="margin-top:16px"><span class="tag">{esc(tag)}</span><span>{date}</span><span>·</span><span>{rt}</span></div>
</div></div>
<section><div class="container"><article class="prose">
<div class="callout"><h3>{take_title}</h3><ul>{''.join(f'<li>{esc(x)}</li>' for x in takes)}</ul></div>
{render_body(post, lang)}
<div class="post-nav">{''.join(nav)}</div>
</article></div></section>
"""
    return head + mid + tail


# ---------------------------------------------------------------- 索引
CARD_RE = re.compile(
    r'<a class="post-card" href="([a-z0-9-]+)\.html">.*?<div class="meta">(\d{4}-\d{2}-\d{2})',
    re.S,
)


def patch_index(lang: str) -> str:
    zh = lang == "zh"
    path = ROOT / lang / "blog" / "index.html"
    text = path.read_text(encoding="utf-8")

    start = text.index('<div class="post-list">') + len('<div class="post-list">')
    end = text.index("</div></div></section>", start)
    grid = text[start:end]

    # 拆出现有卡片（去掉本轮会重新生成的那些，保证幂等）
    cards = []
    pos = 0
    for m in re.finditer(r'<a class="post-card" href="[a-z0-9-]+\.html">.*?</a>', grid, re.S):
        cards.append({"html": m.group(0), "slug": re.search(r'href="([a-z0-9-]+)\.html"', m.group(0)).group(1),
                      "date": re.search(r'<div class="meta">(\d{4}-\d{2}-\d{2})', m.group(0)).group(1)})
        pos = m.end()
    if not cards:
        raise SystemExit("no cards parsed from blog index")
    cards = [c for c in cards if c["slug"] not in SLUGS]

    new_cards = []
    for p in POSTS:
        title = p["title_zh"] if zh else p["title_en"]
        desc = p["desc_zh"] if zh else p["desc_en"]
        tag = p["tag_zh"] if zh else p["tag_en"]
        minutes = read_time(p, lang)
        meta = f'{p["date"]} · {minutes} 分钟阅读' if zh else f'{p["date"]} · {minutes} min read'
        new_cards.append({
            "slug": p["slug"], "date": p["date"],
            "html": f'<a class="post-card" href="{p["slug"]}.html"><span class="tag">{esc(tag)}</span>'
                    f"<h3>{esc(title)}</h3><p>{esc(desc)}</p>"
                    f'<div class="meta">{meta}</div></a>',
        })

    merged = new_cards + cards
    merged.sort(key=lambda c: c["date"], reverse=True)   # 稳定排序：同日保持新增组内部顺序
    text = text[:start] + "".join(c["html"] for c in merged) + text[end:]

    # 篇数描述
    total = len(merged)
    if zh:
        text = re.sub(r"\d+ 篇", f"{total} 篇", text)
    else:
        text = re.sub(r"\b(?:Ten|Eleven|Twelve|Thirteen|Fourteen|Fifteen|Sixteen|Seventeen|Eighteen|Nineteen|Twenty|Twenty-one|Twenty-two)\b(?= (?:practical articles|articles))",
                      NUM_WORDS.get(total, str(total)), text)

    # Blog 结构化数据：按合并后的顺序重建
    blog_ld = {
        "@context": "https://schema.org", "@type": "Blog", "name": "TexForge Blog",
        "inLanguage": "zh-CN" if zh else "en",
        "url": f"{BASE}/{lang}/blog/",
        "blogPost": [
            {"@type": "BlogPosting",
             "headline": re.sub(r"<[^>]+>", "", html.unescape(re.search(r"<h3>(.*?)</h3>", c["html"], re.S).group(1))),
             "url": f"{BASE}/{lang}/blog/{c['slug']}",
             "datePublished": c["date"]}
            for c in merged
        ],
    }
    text = re.sub(r'(<script type="application/ld\+json">)\{"@context":"https://schema.org","@type":"Blog".*?(</script>)',
                  lambda m: m.group(1) + json.dumps(blog_ld, ensure_ascii=False, separators=(",", ":")) + m.group(2),
                  text, count=1, flags=re.S)

    path.write_text(text, encoding="utf-8")
    return f"{lang}/blog/index.html：{total} 张卡片，首卡 {merged[0]['slug']}"


# ---------------------------------------------------------------- sitemap / llms
def patch_sitemap() -> str:
    path = ROOT / "sitemap.xml"
    text = path.read_text(encoding="utf-8")
    added = 0
    rows = []
    for p in POSTS:
        for lang in ("zh", "en"):
            loc = f"{BASE}/{lang}/blog/{p['slug']}"
            if f"<loc>{loc}</loc>" in text:
                continue
            rows.append(
                f'<url><loc>{loc}</loc><lastmod>{p["date"]}</lastmod>'
                f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}/"/>'
                f'<xhtml:link rel="alternate" hreflang="zh-Hans" href="{BASE}/zh/blog/{p["slug"]}"/>'
                f'<xhtml:link rel="alternate" hreflang="en" href="{BASE}/en/blog/{p["slug"]}"/></url>'
            )
            added += 1
    if rows:
        text = text.replace("</urlset>", "\n".join(rows) + "\n</urlset>")
        path.write_text(text, encoding="utf-8")
    return f"sitemap.xml：新增 {added} 条"


def patch_llms() -> str:
    path = ROOT / "llms.txt"
    text = path.read_text(encoding="utf-8")
    added = 0
    lines = []
    for p in POSTS:
        loc = f"{BASE}/en/blog/{p['slug']}"
        if loc in text:
            continue
        lines.append(f"- [{p['title_en']}]({loc}) — {p['desc_en']} ({p['date']})")
        added += 1
    if lines:
        m = re.search(r"^## In-depth guides\n", text, re.M)
        if not m:
            raise SystemExit("llms.txt: section 'In-depth guides' not found")
        # 该小节的最后一行列表项：从标题下一行起，遇到空行或下一个 ## 标题就停
        insert_at = m.end()
        for line_match in re.finditer(r"^- \[.*\n", text[m.end():], re.M):
            if line_match.start() != insert_at - m.end():
                break   # 列表不再连续，说明小节结束
            insert_at = m.end() + line_match.end()
        text = text[:insert_at] + "\n".join(lines) + "\n" + text[insert_at:]
        path.write_text(text, encoding="utf-8")
    return f"llms.txt：新增 {added} 条"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    for p in POSTS:
        for key in ("title_zh", "title_en", "desc_zh", "desc_en"):
            if not p[key].strip():
                raise SystemExit(f"{p['slug']}: empty {key}")
        for lang in ("zh", "en"):
            for path in (ROOT / f"assets/img/blog/{p['slug']}-{lang}.png",
                         ROOT / f"assets/video/blog/{p['slug']}-{lang}.mp4",
                         ROOT / f"assets/video/blog/{p['slug']}-{lang}-poster.jpg"):
                if not path.exists():
                    raise SystemExit(f"missing asset: {path.relative_to(ROOT)}")

    if args.check:
        print(f"校验通过：{len(POSTS)} 篇，素材齐备")
        return

    for idx, p in enumerate(POSTS):
        for lang in ("zh", "en"):
            out = ROOT / lang / "blog" / f"{p['slug']}.html"
            out.write_text(render_post(p, idx, lang), encoding="utf-8")
        print(f"page    {p['slug']}  ({read_time(p, 'zh')} / {read_time(p, 'en')} min)")

    print(patch_index("zh"))
    print(patch_index("en"))
    print(patch_sitemap())
    print(patch_llms())


if __name__ == "__main__":
    main()
