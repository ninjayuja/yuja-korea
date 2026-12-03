#!/usr/bin/env python3
"""Build Yuja's Korea — a fast, multilingual static travel journal.

Usage:
    python3 build.py            # build the site into the repository root
    python3 build.py --strict   # fail when a published post is missing a language
    python3 build.py --no-clean # keep files that are no longer generated

The generated pages live next to the sources so GitHub Pages can serve the
repository root (main / root). Sources stay readable in content/, assets/.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
LANGS = SITE["languages"]
LANG_BY = {lang["code"]: lang for lang in LANGS}
DEFAULT = SITE["default_language"]
UI = SITE["ui"]
CATS = SITE["categories"]
SECTIONS = SITE.get("sections", [])
SECTION_BY = {s["key"]: s for s in SECTIONS}
DURATIONS = SITE.get("durations", [])
STYLES = SITE.get("styles", [])
DUR_BY = {d["key"]: d for d in DURATIONS}
STYLE_BY = {s["key"]: s for s in STYLES}
BASE = SITE["base_url"].rstrip("/")
YEAR = SITE.get("established", "2026")

STRICT = "--strict" in sys.argv
NO_CLEAN = "--no-clean" in sys.argv

written: set[str] = set()
warnings: list[str] = []


# --------------------------------------------------------------------------
# Paths and URLs
# --------------------------------------------------------------------------

def page_path(lang: str, kind: str, slug: str = "") -> str:
    """Root-relative directory path for a page, e.g. 'ja/about/'."""
    prefix = f"{LANG_BY[lang]['dir']}/" if LANG_BY[lang]["dir"] else ""
    if kind == "home":
        return prefix
    if kind in ("stories", "about", "privacy", "contact"):
        return f"{prefix}{kind}/"
    if kind == "section":
        return f"{prefix}{slug}/"
    if kind == "post":
        return f"{prefix}stories/{slug}/"
    raise ValueError(kind)


def loc(value, lang: str) -> str:
    """Read a site.json string that may be a plain string or a per-language map."""
    if isinstance(value, dict):
        return value.get(lang) or value.get(DEFAULT) or ""
    return "" if value is None else str(value)


def section_path(lang: str, key: str) -> str:
    """Category page for a section; 'about' lives on the existing /about/ page."""
    sec = SECTION_BY.get(key, {})
    slug = sec.get("path", key)
    if slug == "about":
        return page_path(lang, "about")
    return page_path(lang, "section", slug)


def dur_label(lang: str, key: str) -> str:
    item = DUR_BY.get(key)
    return loc(item["label"], lang) if item else key.replace("-", " ")


def style_label(lang: str, key: str) -> str:
    item = STYLE_BY.get(key)
    return loc(item["label"], lang) if item else key.replace("-", " ")


def count_label(lang: str, n: int) -> str:
    key = "count_one" if n == 1 else "count_many"
    return t(lang, key).format(n=n)


def rel(from_path: str, to_path: str) -> str:
    """Relative URL from one page path to another (both root-relative)."""
    from_parts = [p for p in from_path.split("/") if p]
    to_parts = [p for p in to_path.split("/") if p]
    common = 0
    while (common < len(from_parts) and common < len(to_parts)
           and from_parts[common] == to_parts[common]):
        common += 1
    up = len(from_parts) - common
    tail = "/".join(to_parts[common:])
    if to_path.endswith("/") and tail:
        tail += "/"
    if not tail:
        return "../" * up if up else "./"
    return "../" * up + tail


def abs_url(path: str) -> str:
    return f"{BASE}/{path}"


def out_file(path: str) -> Path:
    return ROOT / path / "index.html" if path else ROOT / "index.html"


def asset(path: str) -> str:
    return f"assets/{path.lstrip('/')}"


def category_name(lang: str, key: str) -> str:
    entry = CATS.get(key, {})
    return entry.get(lang) or entry.get(DEFAULT) or key.replace("-", " ").title()


def t(lang: str, key: str) -> str:
    return UI[lang].get(key) or UI[DEFAULT].get(key) or key


def fmt_date(lang: str, iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    if lang == "en":
        return f"{d.day} {d.strftime('%B')} {d.year}"
    if lang == "ko":
        return f"{d.year}년 {d.month}월 {d.day}일"
    if lang in ("ja", "zh"):
        return f"{d.year}年{d.month}月{d.day}日"
    if lang == "es":
        months = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
                  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        return f"{d.day} de {months[d.month - 1]} de {d.year}"
    return f"{d.day} tháng {d.month}, {d.year}"


# --------------------------------------------------------------------------
# Content loading
# --------------------------------------------------------------------------

def split_front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    raw = text[3:end].strip("\n")
    body = text[end + 4:].lstrip("\n")
    meta = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        meta[key.strip()] = value
    return meta, body


def load_posts() -> list[dict]:
    posts = []
    posts_dir = CONTENT / "posts"
    if not posts_dir.exists():
        return posts
    for folder in sorted(posts_dir.iterdir()):
        if not folder.is_dir():
            continue
        meta_file = folder / "meta.json"
        if not meta_file.exists():
            warnings.append(f"post folder without meta.json: {folder.name}")
            continue
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        translations = {}
        for lang in LANG_BY:
            md_file = folder / f"{lang}.md"
            if md_file.exists():
                fm, body = split_front_matter(md_file.read_text(encoding="utf-8"))
                if fm.get("status", "published") == "published":
                    translations[lang] = {"fm": fm, "body": body}
        posts.append({
            "slug": meta.get("slug", folder.name),
            "meta": meta,
            "tr": translations,
            "date": meta.get("date", "2026-01-01"),
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


def load_page(name: str, lang: str) -> tuple[dict, str]:
    path = CONTENT / "pages" / f"{name}.{lang}.md"
    if not path.exists():
        if lang != DEFAULT:
            return load_page(name, DEFAULT)
        raise FileNotFoundError(path)
    return split_front_matter(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Markdown (small, dependency-free subset)
# --------------------------------------------------------------------------

def esc(text: str) -> str:
    return html.escape(text, quote=False)


def inline(text: str) -> str:
    text = esc(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)',
                  _inline_img, text)

    def link(m):
        label, target = m.group(1), m.group(2)
        target = html.unescape(target)
        extra = ''
        if target.startswith("http"):
            extra = ' target="_blank" rel="noopener"'
        return f'<a href="{html.escape(target, quote=True)}"{extra}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    return text


def _inline_img(m):
    alt, src, caption = m.group(1), m.group(2), m.group(3) or ""
    src = html.unescape(src)
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return f'<figure class="prose-fig"><img src="{html.escape(src, quote=True)}" alt="{alt}" loading="lazy">{cap}</figure>'


def slugify(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", text)[:60] or "section"


def render_table(lines: list[str]) -> str:
    rows = []
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)
    if len(rows) < 2:
        return ""
    head, body = rows[0], rows[2:]
    out = ['<div class="table-wrap"><table>', "<thead><tr>"]
    for cell in head:
        out.append(f"<th>{inline(cell)}</th>")
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def markdown(body: str) -> tuple[str, list[dict]]:
    """Return (html, headings). Headings carry id/title/level for the TOC."""
    lines = body.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    headings: list[dict] = []
    i = 0
    first_para = True
    counter = 0

    def close_list(tag: str):
        if out and out[-1] == f"</{tag}>":
            out.pop()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped == "---":
            out.append("<hr>")
            i += 1
            continue

        m = re.match(r"^(#{2,3})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            counter += 1
            text = m.group(2).strip()
            hid = f"section-{counter}"
            if level == 2:
                headings.append({"id": hid, "text": text, "level": 2})
            out.append(f'<h{level} id="{hid}">{inline(text)}</h{level}>')
            i += 1
            continue

        if stripped.startswith("!["):
            out.append(inline(stripped))
            i += 1
            continue

        if stripped.startswith(">"):
            quote_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip()[1:].strip())
                i += 1
            quote = " ".join(q for q in quote_lines if q)
            out.append(f"<blockquote><p>{inline(quote)}</p></blockquote>")
            continue

        if stripped.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            out.append(render_table(table_lines))
            continue

        m = re.match(r"^[-*]\s+(.*)$", stripped)
        if m:
            items = []
            while i < len(lines):
                mm = re.match(r"^[-*]\s+(.*)$", lines[i].strip())
                if not mm:
                    break
                items.append(f"<li>{inline(mm.group(1))}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        m = re.match(r"^\d+[.)]\s+(.*)$", stripped)
        if m:
            items = []
            while i < len(lines):
                mm = re.match(r"^\d+[.)]\s+(.*)$", lines[i].strip())
                if not mm:
                    break
                items.append(f"<li>{inline(mm.group(1))}</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        para = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith(("#", ">", "|", "- ", "* ", "!["))
                    or re.match(r"^\d+[.)]\s+", nxt) or nxt == "---"):
                break
            para.append(nxt)
            i += 1
        cls = ' class="first-p"' if first_para else ""
        first_para = False
        out.append(f"<p{cls}>{inline(' '.join(para))}</p>")

    return "\n".join(out), headings


# --------------------------------------------------------------------------
# Templates
# --------------------------------------------------------------------------

LEMON_SVG = """<svg class="lemon" viewBox="0 0 32 32" aria-hidden="true" focusable="false"><path d="M16 29c-6.6 0-12-5.2-12-11.7C4 10.7 9.4 5.5 16 5.5s12 5.2 12 11.8C28 23.8 22.6 29 16 29Z" fill="#E9A83B"/><path d="M16 5.5c.3-2.2 1.9-3.9 4.2-4.2-.2 2.2-1.7 3.9-4.2 4.2Z" fill="#5E7F6E"/><path d="M16 8.6c-3.9 1.9-6 5.2-6 9.1 0 1.1.2 2.2.5 3.2" fill="none" stroke="#F6D79A" stroke-width="1.6" stroke-linecap="round"/></svg>"""


def analytics_head() -> str:
    """Search Console verification and a GA4 tag, injected only when configured in site.json."""
    out = []
    sc = str(SITE.get("search_console_verification", "")).strip()
    ga = str(SITE.get("ga4_id", "")).strip()
    if sc:
        out.append(f'<meta name="google-site-verification" content="{html.escape(sc, quote=True)}">')
    if ga:
        out.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={html.escape(ga, quote=True)}"></script>\n'
            '<script>window.dataLayer=window.dataLayer||[];'
            'function gtag(){dataLayer.push(arguments);}'
            'gtag("js",new Date());'
            f'gtag("config","{html.escape(ga, quote=True)}");</script>'
        )
    return "\n".join(out)


def head(*, lang: str, title: str, description: str, path: str, og_type: str,
         image: str, alternates: list[tuple[str, str]], jsonld: list[dict] | None,
         preload: str = "", noindex: bool = False,
         article_tags: list[str] | None = None) -> str:
    lang_info = LANG_BY[lang]
    canonical = abs_url(path)
    img = image if image.startswith("http") else abs_url(image)
    alts = "\n".join(
        f'<link rel="alternate" hreflang="{LANG_BY[code]["html_lang"]}" href="{abs_url(p)}">'
        for code, p in alternates
    )
    xdefault = dict(alternates).get(DEFAULT)
    if xdefault is not None:
        alts += f'\n<link rel="alternate" hreflang="x-default" href="{abs_url(xdefault)}">'
    og_locales = "\n".join(
        f'<meta property="og:locale:alternate" content="{LANG_BY[code]["og_locale"]}">'
        for code, _ in alternates if code != lang
    )
    ld = ""
    if jsonld:
        for block in jsonld:
            block = {k: v for k, v in block.items() if v is not None}
            ld += ('<script type="application/ld+json">'
                   + json.dumps(block, ensure_ascii=False, separators=(",", ":"))
                   + "</script>\n")
    pre = f'<link rel="preload" as="image" href="{rel(path, preload)}" fetchpriority="high">' if preload else ""
    tags = ""
    for tag in article_tags or []:
        tags += f'<meta property="article:tag" content="{html.escape(tag, quote=True)}">\n'
    analytics = analytics_head()
    if analytics:
        analytics += "\n"
    return f"""<!doctype html>
<html lang="{lang_info['html_lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<meta name="author" content="Yuja">
<meta name="robots" content="{'noindex, follow' if noindex else 'index, follow, max-image-preview:large'}">
<meta name="theme-color" content="#3F5D4E">
<link rel="canonical" href="{canonical}">
{alts}
<meta property="og:site_name" content="{SITE['site_name']}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{html.escape(img)}">
<meta property="og:image:alt" content="{html.escape(SITE['site_name'])} — {html.escape(t(lang, 'hero_title'))}">
<meta property="og:locale" content="{lang_info['og_locale']}">
{og_locales}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title)}">
<meta name="twitter:description" content="{html.escape(description)}">
<meta name="twitter:image" content="{html.escape(img)}">
{tags}{analytics}<link rel="icon" href="{rel(path, 'assets/img/favicon.svg')}" type="image/svg+xml">
<link rel="icon" href="{rel(path, 'assets/img/favicon-32.png')}" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{rel(path, 'assets/img/apple-touch-icon.png')}">
<link rel="stylesheet" href="{rel(path, 'assets/css/style.css')}">
<script src="{rel(path, 'assets/js/site.js')}" defer></script>
{pre}
{ld}</head>
<body>
<a class="skip" href="#main">{t(lang, 'skip')}</a>
"""


def language_bar(lang: str, current: dict[str, str]) -> str:
    links = []
    for info in LANGS:
        code = info["code"]
        target = current.get(code, page_path(code, "home"))
        active = ' aria-current="true"' if code == lang else ""
        cls = ' class="is-active"' if code == lang else ""
        links.append(
            f'<a href="{rel(current["_path"], target)}"{cls}{active} '
            f'lang="{info["html_lang"]}" hreflang="{info["html_lang"]}">{info["label"]}</a>'
        )
    return (f'<nav class="lang-switch" aria-label="{t(lang, "language")}">'
            + "".join(links) + "</nav>")


def header(lang: str, kind: str, current: dict[str, str]) -> str:
    home = page_path(lang, "home")
    here = current["_path"]

    def nav(kind_key: str, path: str, label: str, cls: str = "") -> str:
        active = ' aria-current="page"' if kind == kind_key else ""
        extra = f' class="{cls}"' if cls else ""
        return f'<a href="{rel(here, path)}"{extra}{active}>{label}</a>'

    items = []
    for sec in SECTIONS:
        key = sec["key"]
        active = ' aria-current="page"' if kind == key else ""
        items.append(
            f'<li class="menu-item"><a href="{rel(here, section_path(lang, key))}"{active}>'
            f'<span class="menu-num">{sec["num"]}</span>'
            f'<span class="menu-body"><span class="menu-name">{html.escape(loc(sec["title"], lang))}</span>'
            f'<span class="menu-dec">{html.escape(loc(sec["deck"], lang))}</span></span>'
            '</a></li>'
        )
    menu_items = "\n        ".join(items)
    chevron = ('<svg class="menu-chev" viewBox="0 0 12 8" aria-hidden="true" focusable="false">'
               '<path d="M1 1l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6" '
               'stroke-linecap="round"/></svg>')
    return f"""<div class="topbar">
  <div class="wrap topbar-in">
    <span class="topbar-tag">{t(lang, 'tagline')}</span>
    {language_bar(lang, current)}
  </div>
</div>
<header class="site-head">
  <div class="wrap head-in">
    <a class="brand" href="{rel(here, home)}">
      {LEMON_SVG}<span class="brand-text">Yuja's Korea</span>
    </a>
    <nav class="main-nav" aria-label="Primary">
      {nav('stories', page_path(lang, 'stories'), t(lang, 'nav_stories'), 'nav-link')}
      <details class="menu-drawer">
        <summary class="menu-toggle">
          <span>{t(lang, 'nav_menu')}</span>{chevron}
        </summary>
        <div class="menu-panel">
          <div class="wrap menu-panel-in">
            <div class="menu-head">
              <p class="kicker">{t(lang, 'sections_kicker')}</p>
              <p class="menu-title">{t(lang, 'menu_title')}</p>
              <p class="menu-sub">{t(lang, 'menu_deck')}</p>
            </div>
            <ol class="menu-grid">
        {menu_items}
            </ol>
            <div class="menu-foot">
              <a class="link-arrow" href="{rel(here, page_path(lang, 'stories'))}">{t(lang, 'nav_all_guides')} <span aria-hidden="true">→</span></a>
              <a class="link-arrow" href="{rel(here, page_path(lang, 'contact'))}">{t(lang, 'nav_contact')} <span aria-hidden="true">→</span></a>
            </div>
          </div>
        </div>
      </details>
      {nav('about', page_path(lang, 'about'), t(lang, 'nav_about'), 'nav-link')}
    </nav>
  </div>
</header>
<main id="main">
"""


def footer(lang: str, current: dict[str, str]) -> str:
    home = page_path(lang, "home")
    lang_links = "".join(
        f'<a href="{rel(current["_path"], current.get(info["code"], page_path(info["code"], "home")))}" '
        f'lang="{info["html_lang"]}" hreflang="{info["html_lang"]}">{info["name"]}</a>'
        for info in LANGS
    )
    foot_sections = "".join(
        f'<a href="{rel(current["_path"], section_path(lang, sec["key"]))}">'
        f'{html.escape(loc(sec["title"], lang))}</a>'
        for sec in SECTIONS
    )
    return f"""</main>
<footer class="site-foot">
  <div class="wrap foot-grid">
    <div class="foot-brand">
      <a class="brand brand--foot" href="{rel(current['_path'], home)}">
        {LEMON_SVG}<span class="brand-text">Yuja's Korea</span>
      </a>
      <p>{t(lang, 'footer_blurb')}</p>
      <p class="foot-est">Est. {YEAR} · Incheon → everywhere</p>
    </div>
    <nav class="foot-col foot-col--sections" aria-label="{t(lang, 'footer_explore')}">
      <h2>{t(lang, 'footer_explore')}</h2>
      <div class="foot-section-links">
        {foot_sections}
      </div>
    </nav>
    <nav class="foot-col" aria-label="{t(lang, 'footer_languages')}">
      <h2>{t(lang, 'footer_languages')}</h2>
      {lang_links}
    </nav>
    <div class="foot-col">
      <h2>{t(lang, 'footer_legal')}</h2>
      <a href="{rel(current['_path'], page_path(lang, 'privacy'))}">{t(lang, 'privacy_label')}</a>
      <a href="{SITE['github_url']}" target="_blank" rel="noopener">GitHub</a>
      <a href="{rel(current['_path'], 'sitemap.xml')}">Sitemap</a>
    </div>
  </div>
  <div class="wrap foot-base">
    <p class="foot-slogan">{t(lang, 'slogan')}</p>
    <p class="foot-slogan foot-slogan--sub">{t(lang, 'slogan_secondary')}</p>
    <p>© {YEAR} Yuja's Korea. Written in Korea, with care.</p>
    <p>Photography credited in the captions.</p>
  </div>
</footer>
</body>
</html>
"""


def post_tags(lang: str, post: dict, limit: int = 3) -> str:
    tags = [dur_label(lang, k) for k in post["meta"].get("durations", [])[:1]]
    tags += [style_label(lang, k) for k in post["meta"].get("styles", [])[:limit - 1]]
    tags = [x for x in tags if x]
    if not tags:
        return ""
    return '<p class="card-tags">' + "".join(f"<span>{html.escape(x)}</span>" for x in tags) + "</p>"


def post_card(lang: str, post: dict, from_path: str, big: bool = False) -> str:
    tr = post["tr"].get(lang) or post["tr"].get(DEFAULT)
    if not tr:
        return ""
    fm = tr["fm"]
    meta = post["meta"]
    path = page_path(lang, "post", post["slug"])
    hero = fm.get("hero") or meta.get("hero", "assets/img/hero-namhae.jpg")
    cls = "card card--big" if big else "card"
    minutes = reading_time(lang, tr["body"])
    badge = guide_badge(lang, post)
    datasets = (f' data-card data-durations="{" ".join(meta.get("durations", []))}"'
                f' data-styles="{" ".join(meta.get("styles", []))}"'
                f' data-sections="{" ".join(meta.get("sections", []))}"')
    return f"""<article class="{cls}"{datasets}>
  <a class="card-media" href="{rel(from_path, path)}" tabindex="-1" aria-hidden="true">
    <img src="{rel(from_path, hero)}" alt="" loading="lazy">
  </a>
  <div class="card-body">
    <p class="kicker">{category_name(lang, fm.get('category', 'hidden-places'))}</p>
    {badge}
    <h3 class="card-title"><a href="{rel(from_path, path)}">{html.escape(fm.get('title', post['slug']))}</a></h3>
    <p class="card-deck">{html.escape(fm.get('description', ''))}</p>
    {post_tags(lang, post)}
    <p class="meta">{fmt_date(lang, post['date'])}<span class="dot">·</span>{t(lang, 'min_read').format(n=minutes)}</p>
  </div>
</article>"""


def guide_badge(lang: str, post: dict) -> str:
    """Editorial label separating research-based guides from first-hand reviews."""
    kind = post["meta"].get("guide_type", "research")
    if kind not in ("research", "visited", "mixed"):
        kind = "research"
    return f'<p class="badge-row"><span class="badge badge--{kind}">{t(lang, "guide_type_" + kind)}</span></p>'


def sources_block(lang: str, post: dict) -> str:
    """Verification date plus the official sources the guide was checked against."""
    verified = post["meta"].get("verified") or post["meta"].get("updated") or post["date"]
    entries = []
    for item in post["meta"].get("sources", []):
        url = SITE.get("sources", {}).get(item.get("key", ""), item.get("url", ""))
        if not url:
            warnings.append(f"post '{post['slug']}' source without url: {item}")
            continue
        entries.append(f'<li><a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">{html.escape(item.get("title", url))}</a></li>')
    if not entries:
        return ""
    note = t(lang, "sources_note").format(date=fmt_date(lang, verified))
    return (f'<section class="sources" aria-labelledby="sources-title">'
            f'<h2 id="sources-title">{t(lang, "sources_title")}</h2>'
            f'<p class="sources-note">{note}</p>'
            f'<ul>{"".join(entries)}</ul></section>')


# --------------------------------------------------------------------------
# V1.0 components: sections, filters, travel facts, copy card, sharing
# --------------------------------------------------------------------------

def section_grid(lang: str, from_path: str) -> str:
    """The ten sections as a numbered grid (home page and menu)."""
    items = "".join(
        f'<li><a href="{rel(from_path, section_path(lang, sec["key"]))}">'
        f'<span class="sg-num">{sec["num"]}</span>'
        f'<span class="sg-name">{html.escape(loc(sec["title"], lang))}</span>'
        f'<span class="sg-dec">{html.escape(loc(sec["deck"], lang))}</span></a></li>'
        for sec in SECTIONS
    )
    return f'<ol class="section-grid">{items}</ol>'


def filter_block(lang: str, total: int) -> str:
    """Duration and style filters. Works without JS (all cards stay visible)."""
    def chips(kind: str, rows: list[dict]) -> str:
        out = [f'<button type="button" class="chip is-on" data-filter-key="{kind}" '
               f'data-filter-value="" aria-pressed="true">{t(lang, "filter_all")}</button>']
        for row in rows:
            out.append(f'<button type="button" class="chip" data-filter-key="{kind}" '
                       f'data-filter-value="{row["key"]}" aria-pressed="false">'
                       f'{html.escape(loc(row["label"], lang))}</button>')
        return "".join(out)

    return f"""<form class="filter" data-filter>
  <div class="filter-head">
    <p class="kicker">{t(lang, 'filter_kicker')}</p>
    <p class="filter-status" role="status" aria-live="polite" data-filter-count data-template="{html.escape(t(lang, 'count_many'), quote=True)}" data-template-one="{html.escape(t(lang, 'count_one'), quote=True)}">{count_label(lang, total)}</p>
  </div>
  <div class="filter-group">
    <p class="filter-label">{t(lang, 'filter_duration')}</p>
    <div class="chip-row">{chips('duration', DURATIONS)}</div>
  </div>
  <div class="filter-group">
    <p class="filter-label">{t(lang, 'filter_style')}</p>
    <div class="chip-row">{chips('style', STYLES)}</div>
  </div>
  <div class="filter-foot">
    <button type="button" class="filter-reset" data-filter-reset>{t(lang, 'filter_clear')}</button>
    <p class="filter-note">{t(lang, 'filter_note')}</p>
  </div>
</form>"""


def filtered_grid(lang: str, posts: list[dict], from_path: str) -> str:
    cards = "\n".join(post_card(lang, p, from_path) for p in posts if p["tr"].get(lang))
    return (f'<div class="card-grid card-grid--three" data-filter-grid>\n{cards}\n</div>\n'
            f'<p class="filter-empty" data-filter-empty hidden>{t(lang, "filter_empty")}</p>')


def fact_rows(lang: str, post: dict) -> list[tuple[str, str]]:
    facts = post["meta"].get("facts") or {}
    rows: list[tuple[str, str]] = []
    durations = post["meta"].get("durations", [])
    if durations:
        rows.append((t(lang, "fact_duration"),
                     " · ".join(dur_label(lang, k) for k in durations)))
    if facts.get("best_season"):
        rows.append((t(lang, "fact_season"), loc(facts["best_season"], lang)))
    difficulty = facts.get("difficulty")
    if difficulty:
        rows.append((t(lang, "fact_difficulty"), t(lang, "difficulty_" + str(difficulty))))
    if facts.get("solo_dining"):
        rows.append((t(lang, "fact_solo"), loc(facts["solo_dining"], lang)))
    if facts.get("hours"):
        rows.append((t(lang, "fact_hours"), loc(facts["hours"], lang)))
    if facts.get("closed"):
        rows.append((t(lang, "fact_closed"), loc(facts["closed"], lang)))
    return rows


def facts_block(lang: str, post: dict) -> str:
    """Structured travel facts from meta.json: season, difficulty, cost, hours, map."""
    facts = post["meta"].get("facts") or {}
    rows = fact_rows(lang, post)
    if not rows and not (facts.get("cost") or facts.get("notes") or facts.get("map")):
        return ""

    rows_html = "".join(
        f'<div class="fact-row"><dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd></div>'
        for k, v in rows
    )
    notes = [loc(n, lang) for n in facts.get("notes", [])]
    notes = [n for n in notes if n]
    notes_html = ""
    if notes:
        items = "".join(f"<li>{html.escape(n)}</li>" for n in notes)
        notes_html = (f'<div class="fact-notes"><p class="fact-sub">{t(lang, "fact_notes")}</p>'
                      f"<ul>{items}</ul></div>")

    cost_html = ""
    cost = facts.get("cost") or {}
    if cost.get("items"):
        lines = []
        for item in cost["items"]:
            key = item.get("key", "")
            label = t(lang, "fact_cost_" + key)
            note = loc(item.get("note"), lang)
            cls = ' class="is-total"' if key == "total" else ""
            note_html = f'<small>{html.escape(note)}</small>' if note else ""
            lines.append(f'<li{cls}><span class="cost-label">{html.escape(label)}</span>'
                         f'<b>{html.escape(str(item.get("value", "")))}</b>{note_html}</li>')
        cost_note = loc(cost.get("note"), lang)
        cost_html = (f'<div class="cost-box"><p class="fact-sub">{t(lang, "fact_cost")}</p>'
                     f'<ul class="cost-list">{"".join(lines)}</ul>'
                     + (f'<p class="cost-note">{html.escape(cost_note)}</p>' if cost_note else "")
                     + "</div>")

    map_html = ""
    map_links = []
    map_info = facts.get("map") or {}
    if map_info.get("url"):
        map_links.append(map_info)
    map_links.extend(facts.get("maps") or [])
    map_links = [m for m in map_links if m.get("url")]
    if map_links:
        anchors = []
        for idx, item in enumerate(map_links):
            map_name = loc(item.get("label"), lang)
            prefix = t(lang, "fact_map") if idx == 0 else t(lang, "fact_maps_more")
            anchors.append(f'<a class="link-arrow fact-map" href="{html.escape(item["url"], quote=True)}" '
                           f'target="_blank" rel="noopener"><span>{prefix}'
                           + (f' · {html.escape(map_name)}' if map_name else "")
                           + ' <span aria-hidden="true">→</span></span></a>')
        map_html = '<div class="fact-maps">' + "".join(anchors) + "</div>"

    verified = facts.get("verified") or post["meta"].get("verified") or post["date"]
    modified = facts.get("last_modified") or post["meta"].get("updated") or post["date"]
    meta_line = (f'{t(lang, "fact_verified")} {fmt_date(lang, str(verified))}'
                 f'<span class="dot">·</span>{t(lang, "fact_updated")} {fmt_date(lang, str(modified))}')

    return f"""<section class="facts" aria-labelledby="facts-title-{post['slug']}">
  <p class="kicker" id="facts-title-{post['slug']}">{t(lang, 'facts_title')}</p>
  <dl class="fact-list">{rows_html}</dl>
  {cost_html}
  {notes_html}
  {map_html}
  <p class="fact-verified">{meta_line}</p>
</section>"""


def copy_card_block(lang: str, post: dict) -> str:
    """Korean address and phrases with one-click copy buttons."""
    card = post["meta"].get("copy_card") or {}
    address = card.get("address", "")
    phrases = card.get("phrases") or []
    if not address and not phrases:
        return ""
    slug = post["slug"]
    items = []

    def item(idx: int, label: str, text: str, note: str = "") -> str:
        target = f"copy-{slug}-{idx}"
        hint = f'<p class="copy-hint">{html.escape(note)}</p>' if note else ""
        return f"""<div class="copy-item">
    <p class="copy-label">{html.escape(label)}</p>
    <p class="copy-text" id="{target}" lang="ko">{html.escape(text)}</p>
    <button type="button" class="copy-btn" data-copy="{html.escape(text, quote=True)}"
      data-copied="{html.escape(t(lang, 'copy_copied'), quote=True)}"
      data-failed="{html.escape(t(lang, 'copy_failed'), quote=True)}"
      aria-describedby="{target}"><span class="copy-icon" aria-hidden="true">⧉</span><span data-copy-label>{t(lang, 'copy_button')}</span></button>
    {hint}
  </div>"""

    if address:
        items.append(item(1, t(lang, "copy_address"), address, loc(card.get("address_note"), lang)))
    for i, phrase in enumerate(phrases, start=2):
        kind = str(phrase.get("kind", "ask"))
        items.append(item(i, t(lang, "copy_" + kind), str(phrase.get("ko", ""))))

    return f"""<section class="copy-card" aria-labelledby="copy-title-{slug}">
  <p class="kicker" id="copy-title-{slug}">{t(lang, 'copy_title')}</p>
  <p class="copy-note">{t(lang, 'copy_note')}</p>
  {"".join(items)}
  <p class="visually-hidden" role="status" aria-live="polite" data-copy-status></p>
</section>"""


def share_row(lang: str, post: dict, path: str) -> str:
    """Sharing metadata from meta.json > sns, rendered as intent links and hashtags."""
    sns = post["meta"].get("sns") or {}
    if not sns:
        return ""
    tr = post["tr"].get(lang) or post["tr"].get(DEFAULT)
    title = tr["fm"].get("title", post["slug"]) if tr else post["slug"]
    url = abs_url(path)
    share_image = sns.get("share_image") or post["meta"].get("hero", "assets/img/hero-namhae.jpg")
    hashtags = sns.get("hashtags") or []
    tags_inline = " ".join("#" + re.sub(r"\s+", "", str(tag)) for tag in hashtags)
    text = " ".join(part for part in (title, tags_inline) if part)
    links = [
        f'<a class="share-link" href="https://www.threads.net/intent/post?text={quote(text + " " + url)}" '
        f'target="_blank" rel="noopener">{t(lang, "share_threads")}</a>',
        f'<a class="share-link" href="https://www.pinterest.com/pin/create/button/?url={quote(url)}'
        f'&amp;media={quote(abs_url(share_image))}&amp;description={quote(text)}" '
        f'target="_blank" rel="noopener">{t(lang, "share_pinterest")}</a>',
        f'<a class="share-link" href="https://twitter.com/intent/tweet?text={quote(title)}&amp;url={quote(url)}" '
        f'target="_blank" rel="noopener">{t(lang, "share_x")}</a>',
    ]
    instagram = str(sns.get("instagram", "")).strip()
    if instagram:
        links.append(f'<a class="share-link" href="{html.escape(instagram, quote=True)}" '
                     f'target="_blank" rel="noopener">{t(lang, "share_instagram")}</a>')
    tag_html = ""
    if hashtags:
        tag_html = f'<p class="share-tags"><span>{t(lang, "share_hashtags")}</span>' + "".join(
            f'<em>#{html.escape(str(tag))}</em>' for tag in hashtags) + "</p>"
    return f"""<section class="share-row wrap" aria-labelledby="share-title-{post['slug']}">
  <p class="kicker" id="share-title-{post['slug']}">{t(lang, 'share_title')}</p>
  <div class="share-links">{"".join(links)}</div>
  {tag_html}
</section>"""


def reading_time(lang: str, text: str) -> int:
    if lang in ("ja", "zh"):
        n = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", text))
        return max(1, round(n / 380))
    words = len(re.findall(r"[\w'’-]+", text))
    return max(1, round(words / 200))


def jsonld_person() -> dict:
    person = {
        "@type": "Person",
        "name": "Yuja",
        "description": "A Korean local who writes Yuja's Korea, an independent travel guide to Korea beyond the tourist trail.",
        "knowsLanguage": ["ko", "en"],
        "url": abs_url(page_path(DEFAULT, "about")),
    }
    profiles = [str(v).strip() for v in (SITE.get("sns") or {}).values() if str(v).strip()]
    if profiles:
        person["sameAs"] = profiles
    return person


def jsonld_website(lang: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": SITE["site_name"],
        "url": abs_url(page_path(lang, "home")),
        "inLanguage": LANG_BY[lang]["html_lang"],
        "description": t(lang, "tagline"),
        "author": jsonld_person(),
    }


# --------------------------------------------------------------------------
# Page builders
# --------------------------------------------------------------------------

def write_page(path: str, html_text: str) -> None:
    target = out_file(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html_text, encoding="utf-8")
    written.add(str(target.relative_to(ROOT)))


def base_alternates(lang: str, kind: str, slug: str = "") -> list[tuple[str, str]]:
    return [(code, page_path(code, kind, slug)) for code in LANG_BY]


def build_home(lang: str, posts: list[dict]) -> None:
    path = page_path(lang, "home")
    current = {"_path": path}
    for info in LANGS:
        current[info["code"]] = page_path(info["code"], "home")
    featured = [p for p in posts if p["tr"].get(lang)][:2]
    cards = "\n".join(post_card(lang, p, path, big=True) for p in featured)
    hero_post = featured[0] if featured else None
    second_post = featured[1] if len(featured) > 1 else None
    hero_link = rel(path, page_path(lang, "post", hero_post["slug"])) if hero_post else rel(path, page_path(lang, "stories"))
    second_link = (rel(path, page_path(lang, "post", second_post["slug"]))
                   if second_post else rel(path, page_path(lang, "stories")))
    paragraphs = load_page("home", lang)[1]
    home_html, _ = markdown(paragraphs)
    default_img = "assets/img/daraengi.jpg"
    title = f"{SITE['site_name']} — {t(lang, 'hero_title')}"
    alternates = base_alternates(lang, "home")
    doc = head(lang=lang, title=title, description=t(lang, "tagline"), path=path,
               og_type="website", image=abs_url(default_img), alternates=alternates,
               jsonld=[jsonld_website(lang), {
                   "@context": "https://schema.org", "@type": "Person",
                   **{k: v for k, v in jsonld_person().items() if k != "@type"},
               }], preload=default_img)
    doc += header(lang, "home", current)
    doc += f"""
<section class="hero wrap">
  <div class="hero-copy">
    <p class="kicker">{t(lang, 'hero_kicker')}</p>
    <h1>{t(lang, 'hero_title')}</h1>
    <p class="hero-slogan">{t(lang, 'hero_slogan2')}</p>
    {slogan_translation(lang)}
    <p class="hero-secondary">{t(lang, 'slogan_secondary')}</p>
    <p class="hero-deck">{t(lang, 'hero_deck')}</p>
    <div class="hero-actions">
      <a class="btn btn--solid" href="{hero_link}">{t(lang, 'cta_day_one')}</a>
      <a class="btn btn--ghost" href="{rel(path, page_path(lang, 'about'))}">{t(lang, 'cta_about')}</a>
    </div>
  </div>
  <figure class="hero-figure">
    <img src="{rel(path, default_img)}" alt="Terraced fields stepping down to the sea in Daraengi Village, Namhae" fetchpriority="high">
    <figcaption><span class="cap-place">Namhae, Gyeongsangnam-do</span><span class="cap-credit">{t(lang, 'photo_credit')}: Choi2451 / Wikimedia Commons, CC0</span></figcaption>
  </figure>
</section>

<section class="section section--stories wrap">
  <div class="section-head">
    <p class="kicker">{t(lang, 'featured_kicker')}</p>
    <h2>{t(lang, 'featured_title')}</h2>
    <p>{t(lang, 'featured_deck')}</p>
  </div>
  <div class="card-grid">
    {cards}
  </div>
</section>

<section class="section section--map wrap">
  <div class="section-head">
    <p class="kicker">{t(lang, 'sections_kicker')}</p>
    <h2>{t(lang, 'menu_title')}</h2>
    <p>{t(lang, 'menu_deck')}</p>
  </div>
  {section_grid(lang, path)}
</section>

<section class="panorama" aria-label="Namhae from above">
  <img src="{rel(path, 'assets/img/hero-namhae.jpg')}" alt="Aerial view of Namhae island, its green hills and small harbour meeting the sea" loading="lazy">
  <div class="panorama-overlay wrap">
    <blockquote>
      <p>{t(lang, 'panorama_quote')}</p>
    </blockquote>
    <a class="link-arrow" href="{rel(path, page_path(lang, 'stories'))}">{t(lang, 'panorama_cta')} <span aria-hidden="true">→</span></a>
    <p class="panorama-credit">Namhae from above · {t(lang, 'photo_credit')}: Live Studio / Wikimedia Commons, KOGL Type 1</p>
  </div>
</section>

<section class="section letter wrap">
  <figure class="letter-figure">
    <img src="{rel(path, 'assets/img/yuja.jpg')}" alt="Yuja citrons ripening on a branch" loading="lazy">
    <figcaption>{t(lang, 'photo_credit')}: Nikita / Wikimedia Commons, CC BY 2.0</figcaption>
  </figure>
  <div class="letter-copy">
    <p class="kicker">{t(lang, 'letter_kicker')}</p>
    <h2>{t(lang, 'letter_title')}</h2>
    <p class="letter-deck">{t(lang, 'letter_deck')}</p>
    <div class="letter-prose">{home_html}</div>
    <a class="link-arrow" href="{rel(path, page_path(lang, 'about'))}">{t(lang, 'letter_cta')} <span aria-hidden="true">→</span></a>
  </div>
</section>

<section class="section steps wrap">
  <div class="section-head">
    <p class="kicker">{t(lang, 'steps_kicker')}</p>
    <h2>{t(lang, 'steps_title')}</h2>
    <p>{t(lang, 'steps_deck')}</p>
  </div>
  <ol class="step-grid">
    <li>
      <span class="step-num">01</span>
      <h3><a href="{hero_link if hero_link else rel(path, page_path(lang, 'stories'))}">{t(lang, 'step1_title')}</a></h3>
      <p>{t(lang, 'step1_text')}</p>
    </li>
    <li>
      <span class="step-num">02</span>
      <h3><a href="{hero_link}">{t(lang, 'step2_title')}</a></h3>
      <p>{t(lang, 'step2_text')}</p>
    </li>
    <li>
      <span class="step-num">03</span>
      <h3><a href="{second_link}">{t(lang, 'step3_title')}</a></h3>
      <p>{t(lang, 'step3_text')}</p>
    </li>
  </ol>
  <!-- AdSense: paste your responsive ad unit here after approval. -->
</section>
"""
    doc += footer(lang, current)
    write_page(path, doc)


def slogan_translation(lang: str) -> str:
    """The slogan's faithful translation, shown under the English slogan line."""
    text = SITE["ui"][lang].get("hero_slogan_tr", "")
    return f'<p class="hero-translation" lang="{LANG_BY[lang]["html_lang"]}">{text}</p>' if text else ""


def collection_jsonld(lang: str, path: str, name: str, description: str,
                      posts: list[dict]) -> dict:
    listed = [x for x in posts if x["tr"].get(lang)]
    block = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": name,
        "url": abs_url(path),
        "description": description,
        "inLanguage": LANG_BY[lang]["html_lang"],
        "isPartOf": {"@type": "WebSite", "name": SITE["site_name"], "url": abs_url(page_path(lang, "home"))},
    }
    if listed:
        block["mainEntity"] = {
            "@type": "ItemList",
            "itemListElement": [
                {"@type": "ListItem", "position": i, "name": p["tr"][lang]["fm"].get("title", p["slug"]),
                 "url": abs_url(page_path(lang, "post", p["slug"]))}
                for i, p in enumerate(listed, start=1)
            ],
        }
    return block


def build_stories(lang: str, posts: list[dict]) -> None:
    path = page_path(lang, "stories")
    current = {"_path": path}
    for info in LANGS:
        current[info["code"]] = page_path(info["code"], "stories")
    available = [p for p in posts if p["tr"].get(lang)]
    title = f"{t(lang, 'stories_title')} — {SITE['site_name']}"
    doc = head(lang=lang, title=title, description=t(lang, "stories_deck"),
               path=path, og_type="website", image=abs_url("assets/img/hero-namhae.jpg"),
               alternates=base_alternates(lang, "stories"),
               jsonld=[collection_jsonld(lang, path, t(lang, "stories_title"),
                                         t(lang, "stories_deck"), available)])
    doc += header(lang, "stories", current)
    doc += f"""
<section class="section page-head wrap">
  <p class="kicker">{t(lang, 'nav_stories')}</p>
  <h1>{t(lang, 'stories_title')}</h1>
  <p class="page-deck">{t(lang, 'stories_deck')}</p>
</section>
<section class="section wrap section--filter">
  {filter_block(lang, len(available))}
  {filtered_grid(lang, available, path)}
</section>
"""
    doc += footer(lang, current)
    write_page(path, doc)


def build_section(lang: str, key: str, posts: list[dict]) -> None:
    """One of the ten category pages. Empty sections state their purpose honestly."""
    sec = SECTION_BY.get(key)
    if not sec or sec.get("path") == "about":
        return
    path = section_path(lang, key)
    current = {"_path": path}
    for info in LANGS:
        current[info["code"]] = section_path(info["code"], key)
    title = loc(sec["title"], lang)
    deck = loc(sec["deck"], lang)
    purpose = loc(sec["purpose"], lang)
    available = [p for p in posts if p["tr"].get(lang)]
    matching = [p for p in available if key in (p["meta"].get("sections") or [])]
    is_plan = key == "plan-your-trip"
    listed = available if is_plan else matching

    doc = head(lang=lang, title=f"{title} — {SITE['site_name']}", description=deck or purpose,
               path=path, og_type="website", image=abs_url("assets/img/hero-namhae.jpg"),
               alternates=base_alternates(lang, "section", sec["path"]),
               jsonld=[collection_jsonld(lang, path, title, purpose, listed)])
    doc += header(lang, key, current)
    doc += f"""
<section class="section page-head wrap">
  <p class="kicker">{t(lang, 'sections_kicker')} <span class="kicker-sep">·</span>{sec['num']}</p>
  <h1>{html.escape(title)}</h1>
  <p class="page-deck">{html.escape(deck)}</p>
</section>
"""
    if listed:
        if is_plan:
            doc += f"""<section class="section wrap section--filter">
  <p class="section-note">{html.escape(purpose)}</p>
  {filter_block(lang, len(listed))}
  <p class="notice notice--soft">{t(lang, 'section_plan_note')}</p>
  {filtered_grid(lang, listed, path)}
</section>
"""
        else:
            doc += f"""<section class="section wrap">
  <p class="section-note">{html.escape(purpose)}</p>
  <p class="filter-status filter-status--inline">{count_label(lang, len(listed))}</p>
  <div class="card-grid card-grid--three">
    {''.join(post_card(lang, p, path) for p in listed)}
  </div>
</section>
"""
    else:
        index = [s["key"] for s in SECTIONS].index(key)
        keys = [s["key"] for s in SECTIONS]
        nearby = [keys[(index + i) % len(keys)] for i in range(1, 4)]
        nearby = [k for k in nearby if k != key][:3]
        elsewhere = "".join(
            f'<li><a href="{rel(path, section_path(lang, k))}">'
            f'<span class="menu-num">{SECTION_BY[k]["num"]}</span>'
            f'{html.escape(loc(SECTION_BY[k]["title"], lang))}</a></li>'
            for k in nearby
        )
        doc += f"""<section class="section wrap">
  <div class="empty-state">
    <p class="empty-purpose">{html.escape(purpose)}</p>
    <div class="empty-notice">
      <p class="empty-title">{t(lang, 'section_coming_title')}</p>
      <p>{t(lang, 'section_coming_text')}</p>
    </div>
    <div class="empty-elsewhere">
      <p class="filter-label">{t(lang, 'section_elsewhere')}</p>
      <ul>{elsewhere}</ul>
    </div>
    <a class="link-arrow" href="{rel(path, page_path(lang, 'stories'))}">{t(lang, 'section_all_guides')} <span aria-hidden="true">→</span></a>
  </div>
</section>
"""
    doc += footer(lang, current)
    write_page(path, doc)


def build_content_page(lang: str, name: str, kind: str, posts: list[dict]) -> None:
    path = page_path(lang, kind)
    current = {"_path": path}
    for info in LANGS:
        current[info["code"]] = page_path(info["code"], kind)
    fm, body = load_page(name, lang)
    body = resolve_tokens(body, lang, path, posts)
    body_html, _ = markdown(body)
    title = fm.get("title") or t(lang, f"{kind}_kicker")
    description = fm.get("description") or t(lang, "tagline")
    image = fm.get("hero") or "assets/img/yuja.jpg"
    doc = head(lang=lang, title=f"{title} — {SITE['site_name']}", description=description,
               path=path, og_type="website", image=abs_url(image),
               alternates=base_alternates(lang, kind),
               jsonld=[{
                   "@context": "https://schema.org",
                   "@type": "AboutPage" if kind == "about" else "WebPage",
                   "name": title, "url": abs_url(path),
                   "description": description,
                   "inLanguage": LANG_BY[lang]["html_lang"],
                   **({"mainEntity": jsonld_person()} if kind == "about" else {}),
               }])
    doc += header(lang, kind, current)
    doc += f"""
<section class="section page-head wrap">
  <p class="kicker">{t(lang, kind + '_kicker')}</p>
  <h1>{html.escape(title)}</h1>
  <p class="page-deck">{html.escape(description)}</p>
</section>
<section class="section wrap prose-page">
  <div class="prose">
    {body_html}
  </div>
  {contact_block(lang, path) if kind == 'contact' else ''}
</section>
"""
    doc += footer(lang, current)
    write_page(path, doc)


def contact_block(lang: str, path: str) -> str:
    email = SITE.get("contact_email", "").strip()
    if email:
        return (f'<div class="contact-box"><p class="kicker">{t(lang, "contact_kicker")}</p>'
                f'<p><a class="mail" href="mailto:{email}">{email}</a></p></div>')
    return (f'<div class="contact-box"><p class="kicker">{t(lang, "contact_kicker")}</p>'
            f'<p><a class="mail" href="{SITE["github_url"]}/issues" target="_blank" rel="noopener">'
            f'Open an issue on GitHub</a></p></div>')


def build_post(lang: str, post: dict, posts: list[dict]) -> None:
    tr = post["tr"].get(lang)
    if not tr:
        return
    fm, body = tr["fm"], tr["body"]
    path = page_path(lang, "post", post["slug"])
    current = {"_path": path}
    available = [(code, page_path(code, "post", post["slug"]))
                 for code in LANG_BY if post["tr"].get(code)]
    for info in LANGS:
        current[info["code"]] = page_path(info["code"], "post", post["slug"]) if post["tr"].get(info["code"]) else page_path(info["code"], "home")
    hero = fm.get("hero") or post["meta"].get("hero", "assets/img/hero-namhae.jpg")
    title = fm.get("title", post["slug"])
    description = fm.get("description", "")
    facts = post["meta"].get("facts") or {}
    primary = (post["meta"].get("sections") or ["start-here"])[0]
    primary_sec = SECTION_BY.get(primary) or {}
    date_modified = str(facts.get("last_modified") or fm.get("updated", post["date"]))
    minutes = reading_time(lang, body)
    # tokens: links to other pages/posts in the same language
    body = resolve_tokens(body, lang, path, posts)
    body_html, headings = markdown(body)
    toc = ""
    if len(headings) >= 3:
        items = "".join(f'<li><a href="#{h["id"]}">{inline(h["text"])}</a></li>' for h in headings if h["level"] == 2)
        toc = (f'<aside class="toc" aria-label="{t(lang, "in_story")}">'
               f'<p class="toc-title">{t(lang, "in_story")}</p><ol>{items}</ol></aside>')
    related_wanted = facts.get("related") or []
    by_slug = {p["slug"]: p for p in posts}
    related = [by_slug[s] for s in related_wanted
               if s in by_slug and s != post["slug"] and by_slug[s]["tr"].get(lang)]
    if not related:
        related = [p for p in posts if p["slug"] != post["slug"] and p["tr"].get(lang)][:2]
    related_html = "".join(post_card(lang, p, path) for p in related)
    crumb_sec_name = (loc(primary_sec["title"], lang) if primary_sec.get("title")
                      else t(lang, "breadcrumb_stories"))
    crumb_sec_path = section_path(lang, primary) if primary_sec else page_path(lang, "stories")
    crumb_sec_href = rel(path, crumb_sec_path)
    crumbs = f"""<nav class="crumbs" aria-label="Breadcrumb">
      <a href="{rel(path, page_path(lang, 'home'))}">{t(lang, 'breadcrumb_home')}</a>
      <span aria-hidden="true">/</span>
      <a href="{crumb_sec_href}">{html.escape(crumb_sec_name)}</a>
      <span aria-hidden="true">/</span>
      <span aria-current="page">{html.escape(title)}</span>
    </nav>"""
    kicker = category_name(lang, fm.get("category", "hidden-places"))
    if post["meta"].get("series"):
        kicker += f'<span class="kicker-sep">·</span>{t(lang, "series_label")}'
    caption = fm.get("caption", "")
    credit = fm.get("credit", "")
    cap_html = ""
    if caption or credit:
        cap_html = (f'<figcaption>{html.escape(caption)}'
                    + (f'<span class="cap-credit">{html.escape(credit)}</span>' if credit else "")
                    + "</figcaption>")
    alt = html.escape(fm.get("hero_alt", title))
    jsonld = [{
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": title,
        "description": description,
        "image": [abs_url(hero)],
        "datePublished": post["date"],
        "dateModified": date_modified,
        "inLanguage": LANG_BY[lang]["html_lang"],
        "articleSection": loc(primary_sec["title"], lang) if primary_sec else category_name(lang, fm.get("category", "hidden-places")),
        "keywords": ", ".join(str(x) for x in (post["meta"].get("sns") or {}).get("hashtags", [])) or None,
        "genre": t(lang, "guide_type_" + (post["meta"].get("guide_type") or "research")),
        "isAccessibleForFree": True,
        "citation": [SITE.get("sources", {}).get(item.get("key", ""), item.get("url", ""))
                     for item in post["meta"].get("sources", [])
                     if SITE.get("sources", {}).get(item.get("key", ""), item.get("url", ""))],
        "author": jsonld_person(),
        "publisher": {"@type": "Organization", "name": SITE["site_name"],
                      "logo": {"@type": "ImageObject", "url": abs_url("assets/img/apple-touch-icon.png"),
                               "width": 180, "height": 180}},
        "mainEntityOfPage": {"@type": "WebPage", "@id": abs_url(path)},
    }, {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": t(lang, "breadcrumb_home"), "item": abs_url(page_path(lang, "home"))},
            {"@type": "ListItem", "position": 2, "name": crumb_sec_name, "item": abs_url(crumb_sec_path)},
            {"@type": "ListItem", "position": 3, "name": title, "item": abs_url(path)},
        ],
    }]
    doc = head(lang=lang, title=f"{title} — {SITE['site_name']}", description=description,
               path=path, og_type="article", image=abs_url(hero), alternates=available,
               jsonld=jsonld, preload=hero,
               article_tags=[str(x) for x in (post["meta"].get("sns") or {}).get("hashtags", [])])
    doc += header(lang, primary if primary_sec else "stories", current)
    badge = guide_badge(lang, post)
    verified_chip = (f'<p class="verified-chip">\u2022 {t(lang, "verified_on").format(date=fmt_date(lang, post["meta"].get("verified", post["meta"].get("updated", post["date"]))))}</p>')
    doc += f"""
<article class="post">
  <div class="wrap post-head">
    {crumbs}
    <p class="kicker">{kicker}</p>
    <h1>{html.escape(title)}</h1>
    <p class="post-deck">{html.escape(description)}</p>
    <div class="badge-row">{badge.replace('<p class="badge-row">', '').replace('</p>', '')}{verified_chip.replace('<p class="verified-chip">', '<span class="verified-chip">').replace('</p>', '</span>')}</div>
    <p class="meta post-meta">{t(lang, 'by_author')}<span class="dot">·</span>{fmt_date(lang, post['date'])}<span class="dot">·</span>{t(lang, 'min_read').format(n=minutes)}</p>
  </div>
  <figure class="post-hero wrap">
    <img src="{rel(path, hero)}" alt="{alt}" fetchpriority="high">
    {cap_html}
  </figure>
  <aside class="wrap trip-tools">
    {facts_block(lang, post)}
    {copy_card_block(lang, post)}
  </aside>
  <div class="wrap post-body">
    {toc}
    <div class="prose">
      {body_html}
      <p class="post-signoff">{t(lang, 'signoff')}</p>
      {sources_block(lang, post)}
    </div>
  </div>
  <!-- AdSense: paste your in-article responsive unit here after approval. -->
  {share_row(lang, post, path)}
  <aside class="wrap author-box">
    <div class="author-mark">{LEMON_SVG}</div>
    <div>
      <p class="kicker">{t(lang, 'by_author')}</p>
      <p class="author-bio">{t(lang, 'letter_deck')} <a href="{rel(path, page_path(lang, 'about'))}">{t(lang, 'letter_cta')} →</a></p>
    </div>
  </aside>
  <section class="section wrap related">
    <div class="section-head">
      <p class="kicker">{t(lang, 'related')}</p>
      <h2>{t(lang, 'stories_title')}</h2>
    </div>
    <div class="card-grid">{related_html}</div>
  </section>
</article>
"""
    doc += footer(lang, current)
    write_page(path, doc)


def resolve_tokens(text: str, lang: str, from_path: str, posts: list[dict]) -> str:
    mapping = {
        "home": page_path(lang, "home"),
        "stories": page_path(lang, "stories"),
        "about": page_path(lang, "about"),
        "contact": page_path(lang, "contact"),
        "privacy": page_path(lang, "privacy"),
    }
    for key, target in mapping.items():
        text = text.replace("{{" + key + "}}", rel(from_path, target))
    text = re.sub(r"\{\{post:([a-z0-9-]+)\}\}", lambda m: rel(
        from_path,
        page_path(lang, "post", m.group(1)) if any(p["slug"] == m.group(1) and p["tr"].get(lang) for p in posts)
        else page_path(DEFAULT, "post", m.group(1))
    ), text)
    text = re.sub(r"\{\{asset:([^}]+)\}\}", lambda m: rel(from_path, "assets/img/" + m.group(1).strip()), text)
    text = re.sub(r"\{\{section:([a-z0-9-]+)\}\}",
                  lambda m: rel(from_path, section_path(lang, m.group(1))) if m.group(1) in SECTION_BY else m.group(0),
                  text)
    text = text.replace("{{year}}", YEAR)
    text = text.replace("{{github}}", SITE["github_url"])
    text = text.replace("{{site}}", SITE["site_name"])
    text = re.sub(r"\{\{src:([a-z0-9_]+)\}\}",
                  lambda m: SITE.get("sources", {}).get(m.group(1), ""), text)
    return text


def build_404() -> None:
    lang = DEFAULT
    path = "404"
    current = {"_path": ""}
    for code in LANG_BY:
        current[code] = page_path(code, "home")
    doc = head(lang=lang, title=f"404 — {SITE['site_name']}", description=t(lang, "not_found_text"),
               path="", og_type="website", image=abs_url("assets/img/hero-namhae.jpg"),
               alternates=[], jsonld=None, noindex=True)
    # GitHub Pages serves 404.html at any missing path, so anchor relative URLs at the site root.
    doc = doc.replace("<head>\n", f'<head>\n<base href="{BASE}/">\n', 1)
    doc += header(lang, "home", current)
    doc += f"""<section class="section page-head wrap">
  <p class="kicker">404</p>
  <h1>{t(lang, 'not_found_title')}</h1>
  <p class="page-deck">{t(lang, 'not_found_text')}</p>
  <p class="hero-actions"><a class="btn btn--solid" href="{rel('', page_path(lang, 'home'))}">{t(lang, 'back_home')}</a></p>
</section>"""
    doc += footer(lang, current)
    target = ROOT / "404.html"
    target.write_text(doc, encoding="utf-8")
    written.add("404.html")


# --------------------------------------------------------------------------
# Sitemap, robots, housekeeping
# --------------------------------------------------------------------------

def build_sitemap(posts: list[dict]) -> None:
    today = date.today().isoformat()
    entries: list[str] = []
    groups: list[tuple] = [
        (lambda code: page_path(code, "home"), today, "weekly", "1.0"),
        (lambda code: page_path(code, "stories"), today, "weekly", "0.8"),
    ]
    for sec in SECTIONS:
        if sec.get("path") == "about":
            continue  # the about page is added below as a content page
        groups.append((lambda code, k=sec["key"]: section_path(code, k), today, "monthly", "0.7"))
    groups += [
        (lambda code: page_path(code, "about"), today, "monthly", "0.6"),
        (lambda code: page_path(code, "contact"), today, "yearly", "0.4"),
        (lambda code: page_path(code, "privacy"), today, "yearly", "0.3"),
    ]
    for fn, lastmod, freq, prio in groups:
        alternates = [(code, fn(code)) for code in LANG_BY]
        for code in LANG_BY:
            entries.append(sitemap_entry(fn(code), lastmod, freq, prio, alternates))
    for post in posts:
        lastmod = (post["meta"].get("facts") or {}).get("last_modified") \
            or post["meta"].get("updated", post["date"])
        alts = [(code, page_path(code, "post", post["slug"])) for code in LANG_BY if post["tr"].get(code)]
        for code in post["tr"]:
            entries.append(sitemap_entry(page_path(code, "post", post["slug"]), str(lastmod), "monthly", "0.9", alts))
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
           + "\n".join(entries) + "\n</urlset>\n")
    (ROOT / "sitemap.xml").write_text(xml, encoding="utf-8")
    written.add("sitemap.xml")


def sitemap_entry(path: str, lastmod: str, changefreq: str, priority: str,
                  alternates: list[tuple[str, str]]) -> str:
    alts = "".join(
        f'    <xhtml:link rel="alternate" hreflang="{LANG_BY[code]["html_lang"]}" href="{abs_url(p)}"/>\n'
        for code, p in alternates
    )
    default_alt = dict(alternates).get(DEFAULT)
    if default_alt is not None:
        alts += f'    <xhtml:link rel="alternate" hreflang="x-default" href="{abs_url(default_alt)}"/>\n'
    return (f'  <url>\n    <loc>{abs_url(path)}</loc>\n    <lastmod>{lastmod}</lastmod>\n'
            f'    <changefreq>{changefreq}</changefreq>\n    <priority>{priority}</priority>\n'
            f'{alts}  </url>')


def build_robots() -> None:
    (ROOT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nDisallow: /content/\n\n"
        f"Sitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    written.update({"robots.txt", ".nojekyll"})


def clean_stale() -> None:
    if NO_CLEAN:
        return
    manifest = ROOT / ".build-manifest.json"
    old = set()
    if manifest.exists():
        try:
            old = set(json.loads(manifest.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            old = set()
    for stale in sorted(old - written):
        target = ROOT / stale
        if target.is_file():
            target.unlink()
            print(f"  removed stale {stale}")
    manifest.write_text(json.dumps(sorted(written), indent=1), encoding="utf-8")
    # prune empty directories that we just emptied (never source dirs)
    section_dirs = [s["path"] for s in SECTIONS if s.get("path") != "about"]
    for folder in ["stories", "about", "privacy", "contact", "ko", "ja", "zh", "es", "vi"] + section_dirs:
        for sub in sorted((ROOT / folder).glob("**/")):
            try:
                sub.rmdir()
            except OSError:
                pass


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------

def verify() -> list[str]:
    errors: list[str] = []
    html_files = [ROOT / "index.html", ROOT / "404.html"] + [
        p for p in ROOT.glob("**/index.html") if not p.relative_to(ROOT).parts[0] in {"content", "assets", ".git"}
    ]
    html_files = sorted(set(html_files))
    checked = 0
    for file in html_files:
        text = file.read_text(encoding="utf-8")
        if "<title>" not in text or 'name="description"' not in text or 'rel="canonical"' not in text:
            errors.append(f"{file.relative_to(ROOT)}: missing title/description/canonical")
        for attr in re.findall(r'(?:href|src)="([^"]+)"', text):
            if attr.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:")):
                continue
            clean = attr.split("#")[0].split("?")[0]
            if not clean:
                continue
            target = (file.parent / clean).resolve()
            if clean.endswith("/") or target.is_dir():
                target = target / "index.html"
            checked += 1
            if not target.exists():
                errors.append(f"{file.relative_to(ROOT)}: broken link {attr}")
    # hreflang targets exist
    for file in html_files:
        text = file.read_text(encoding="utf-8")
        if 'hreflang="x-default"' not in text and file.relative_to(ROOT).as_posix() != "404.html":
            errors.append(f"{file.relative_to(ROOT)}: missing hreflang x-default")
        for alt in re.findall(r'hreflang="[^"]+" href="([^"]+)"', text):
            if not alt.startswith(BASE):
                errors.append(f"{file.relative_to(ROOT)}: hreflang outside base {alt}")
                continue
            relpath = alt[len(BASE):].strip("/")
            target = (ROOT / relpath / "index.html") if relpath else ROOT / "index.html"
            if not target.exists():
                errors.append(f"{file.relative_to(ROOT)}: hreflang target missing {alt}")
        # JSON-LD must parse, and canonical/og:url must agree
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
            try:
                json.loads(block)
            except json.JSONDecodeError as exc:
                errors.append(f"{file.relative_to(ROOT)}: invalid JSON-LD ({exc})")
        canon = re.search(r'<link rel="canonical" href="([^"]+)">', text)
        og = re.search(r'<meta property="og:url" content="([^"]+)">', text)
        if canon and og and canon.group(1) != og.group(1):
            errors.append(f"{file.relative_to(ROOT)}: canonical and og:url differ")
        if canon and not canon.group(1).startswith(BASE):
            errors.append(f"{file.relative_to(ROOT)}: canonical outside base url")
    # V1.0 structure: every section page exists in every language, ten menu links per page,
    # every copy button carries text and every filter chip points at a known duration/style.
    for lang in LANG_BY:
        for sec in SECTIONS:
            target = out_file(section_path(lang, sec["key"]))
            if not target.exists():
                errors.append(f"missing section page {section_path(lang, sec['key'])}")
    for file in html_files:
        text = file.read_text(encoding="utf-8")
        if file.relative_to(ROOT).as_posix() != "404.html" and text.count('class="menu-item"') != len(SECTIONS):
            errors.append(f"{file.relative_to(ROOT)}: menu has {text.count('class=\"menu-item\"')} of {len(SECTIONS)} sections")
        for copy_text in re.findall(r'<button[^>]*class="copy-btn"[^>]*data-copy="([^"]*)"', text):
            if not copy_text.strip():
                errors.append(f"{file.relative_to(ROOT)}: copy button without text")
        for kind, value in re.findall(r'data-filter-key="([a-z]+)" data-filter-value="([^"]*)"', text):
            if not value:
                continue
            known = DUR_BY if kind == "duration" else STYLE_BY if kind == "style" else {}
            if value not in known:
                errors.append(f"{file.relative_to(ROOT)}: unknown {kind} filter value {value}")
        for card in re.findall(r'data-card data-durations="([^"]*)" data-styles="([^"]*)"', text):
            for value in card[0].split():
                if value not in DUR_BY:
                    errors.append(f"{file.relative_to(ROOT)}: card has unknown duration {value}")
            for value in card[1].split():
                if value not in STYLE_BY:
                    errors.append(f"{file.relative_to(ROOT)}: card has unknown style {value}")
    print(f"Checked {len(html_files)} pages and {checked} local links.")
    return errors


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> int:
    posts = load_posts()
    for post in posts:
        if not post["tr"]:
            continue  # every language is still a draft
        missing = [code for code in LANG_BY if code not in post["tr"]]
        if missing:
            msg = f"post '{post['slug']}' missing translations: {', '.join(missing)}"
            warnings.append(msg)
    for lang in LANG_BY:
        build_home(lang, posts)
        build_stories(lang, posts)
        for sec in SECTIONS:
            build_section(lang, sec["key"], posts)
        build_content_page(lang, "about", "about", posts)
        build_content_page(lang, "privacy", "privacy", posts)
        build_content_page(lang, "contact", "contact", posts)
        for post in posts:
            build_post(lang, post, posts)
    build_404()
    build_sitemap(posts)
    build_robots()
    clean_stale()

    print(f"Built {len(written)} files in {ROOT}")
    for post in posts:
        print(f"  · {post['slug']} — {', '.join(post['tr'])}")
    for warning in warnings:
        print(f"  ! {warning}")

    errors = verify()
    if errors:
        print("\nVERIFY FAILED:")
        for err in errors:
            print("  ✗", err)
        return 1
    print("All internal links and assets resolve.")
    if STRICT and warnings:
        print("Strict mode: missing translations count as errors.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
