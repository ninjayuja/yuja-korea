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

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
LANGS = SITE["languages"]
LANG_BY = {lang["code"]: lang for lang in LANGS}
DEFAULT = SITE["default_language"]
UI = SITE["ui"]
CATS = SITE["categories"]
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
    if kind == "post":
        return f"{prefix}stories/{slug}/"
    raise ValueError(kind)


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


def head(*, lang: str, title: str, description: str, path: str, og_type: str,
         image: str, alternates: list[tuple[str, str]], jsonld: list[dict] | None,
         preload: str = "", noindex: bool = False) -> str:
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
            ld += ('<script type="application/ld+json">'
                   + json.dumps(block, ensure_ascii=False, separators=(",", ":"))
                   + "</script>\n")
    pre = f'<link rel="preload" as="image" href="{rel(path, preload)}" fetchpriority="high">' if preload else ""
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
<link rel="icon" href="{rel(path, 'assets/img/favicon.svg')}" type="image/svg+xml">
<link rel="icon" href="{rel(path, 'assets/img/favicon-32.png')}" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{rel(path, 'assets/img/apple-touch-icon.png')}">
<link rel="stylesheet" href="{rel(path, 'assets/css/style.css')}">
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

    def nav(kind_key: str, path: str, label: str) -> str:
        active = ' aria-current="page"' if kind == kind_key else ""
        return f'<a href="{rel(current["_path"], path)}"{active}>{label}</a>'

    return f"""<div class="topbar">
  <div class="wrap topbar-in">
    <span class="topbar-tag">{t(lang, 'tagline')}</span>
    {language_bar(lang, current)}
  </div>
</div>
<header class="site-head">
  <div class="wrap head-in">
    <a class="brand" href="{rel(current['_path'], home)}">
      {LEMON_SVG}<span class="brand-text">Yuja's Korea</span>
    </a>
    <nav class="main-nav" aria-label="Primary">
      {nav('home', home, t(lang, 'nav_home'))}
      {nav('stories', page_path(lang, 'stories'), t(lang, 'nav_stories'))}
      {nav('about', page_path(lang, 'about'), t(lang, 'nav_about'))}
      {nav('contact', page_path(lang, 'contact'), t(lang, 'nav_contact'))}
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
    <nav class="foot-col" aria-label="{t(lang, 'footer_explore')}">
      <h2>{t(lang, 'footer_explore')}</h2>
      <a href="{rel(current['_path'], home)}">{t(lang, 'nav_home')}</a>
      <a href="{rel(current['_path'], page_path(lang, 'stories'))}">{t(lang, 'nav_stories')}</a>
      <a href="{rel(current['_path'], page_path(lang, 'about'))}">{t(lang, 'nav_about')}</a>
      <a href="{rel(current['_path'], page_path(lang, 'contact'))}">{t(lang, 'nav_contact')}</a>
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
    <p>© {YEAR} Yuja's Korea. Written in Korea, with care.</p>
    <p>Photography credited in the captions.</p>
  </div>
</footer>
</body>
</html>
"""


def post_card(lang: str, post: dict, from_path: str, big: bool = False) -> str:
    tr = post["tr"].get(lang) or post["tr"].get(DEFAULT)
    if not tr:
        return ""
    fm = tr["fm"]
    path = page_path(lang, "post", post["slug"])
    hero = fm.get("hero") or post["meta"].get("hero", "assets/img/hero-namhae.jpg")
    cls = "card card--big" if big else "card"
    minutes = reading_time(lang, tr["body"])
    badge = guide_badge(lang, post)
    return f"""<article class="{cls}">
  <a class="card-media" href="{rel(from_path, path)}" tabindex="-1" aria-hidden="true">
    <img src="{rel(from_path, hero)}" alt="" loading="lazy">
  </a>
  <div class="card-body">
    <p class="kicker">{category_name(lang, fm.get('category', 'hidden-places'))}</p>
    {badge}
    <h3 class="card-title"><a href="{rel(from_path, path)}">{html.escape(fm.get('title', post['slug']))}</a></h3>
    <p class="card-deck">{html.escape(fm.get('description', ''))}</p>
    <p class="meta">{fmt_date(lang, post['date'])}<span class="dot">·</span>{t(lang, 'min_read').format(n=minutes)}</p>
  </div>
</article>"""


def guide_badge(lang: str, post: dict) -> str:
    """Editorial label separating research-based guides from first-hand reviews."""
    kind = post["meta"].get("guide_type", "research")
    if kind not in ("research", "visited"):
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


def reading_time(lang: str, text: str) -> int:
    if lang in ("ja", "zh"):
        n = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", text))
        return max(1, round(n / 380))
    words = len(re.findall(r"[\w'’-]+", text))
    return max(1, round(words / 200))


def jsonld_person() -> dict:
    return {
        "@type": "Person",
        "name": "Yuja",
        "description": "A Korean local who writes Yuja's Korea, an independent travel guide to Korea beyond the tourist trail.",
        "knowsLanguage": ["ko", "en"],
        "url": abs_url(page_path(DEFAULT, "about")),
    }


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


def build_stories(lang: str, posts: list[dict]) -> None:
    path = page_path(lang, "stories")
    current = {"_path": path}
    for info in LANGS:
        current[info["code"]] = page_path(info["code"], "stories")
    available = [p for p in posts if p["tr"].get(lang)]
    cards = "\n".join(post_card(lang, p, path) for p in available)
    title = f"{t(lang, 'stories_title')} — {SITE['site_name']}"
    doc = head(lang=lang, title=title, description=t(lang, "stories_deck"),
               path=path, og_type="website", image=abs_url("assets/img/hero-namhae.jpg"),
               alternates=base_alternates(lang, "stories"),
               jsonld=[{
                   "@context": "https://schema.org", "@type": "CollectionPage",
                   "name": t(lang, "stories_title"), "url": abs_url(path),
                   "inLanguage": LANG_BY[lang]["html_lang"],
               }])
    doc += header(lang, "stories", current)
    doc += f"""
<section class="section page-head wrap">
  <p class="kicker">{t(lang, 'nav_stories')}</p>
  <h1>{t(lang, 'stories_title')}</h1>
  <p class="page-deck">{t(lang, 'stories_deck')}</p>
</section>
<section class="section wrap">
  <div class="card-grid card-grid--three">{cards}</div>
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
    minutes = reading_time(lang, body)
    # tokens: links to other pages/posts in the same language
    body = resolve_tokens(body, lang, path, posts)
    body_html, headings = markdown(body)
    toc = ""
    if len(headings) >= 3:
        items = "".join(f'<li><a href="#{h["id"]}">{inline(h["text"])}</a></li>' for h in headings if h["level"] == 2)
        toc = (f'<aside class="toc" aria-label="{t(lang, "in_story")}">'
               f'<p class="toc-title">{t(lang, "in_story")}</p><ol>{items}</ol></aside>')
    related = [p for p in posts if p["slug"] != post["slug"] and p["tr"].get(lang)][:2]
    related_html = "".join(post_card(lang, p, path) for p in related)
    crumbs = f"""<nav class="crumbs" aria-label="Breadcrumb">
      <a href="{rel(path, page_path(lang, 'home'))}">{t(lang, 'breadcrumb_home')}</a>
      <span aria-hidden="true">/</span>
      <a href="{rel(path, page_path(lang, 'stories'))}">{t(lang, 'breadcrumb_stories')}</a>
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
        "dateModified": fm.get("updated", post["date"]),
        "inLanguage": LANG_BY[lang]["html_lang"],
        "articleSection": category_name(lang, fm.get("category", "hidden-places")),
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
            {"@type": "ListItem", "position": 2, "name": t(lang, "breadcrumb_stories"), "item": abs_url(page_path(lang, "stories"))},
            {"@type": "ListItem", "position": 3, "name": title, "item": abs_url(path)},
        ],
    }]
    doc = head(lang=lang, title=f"{title} — {SITE['site_name']}", description=description,
               path=path, og_type="article", image=abs_url(hero), alternates=available,
               jsonld=jsonld, preload=hero)
    doc += header(lang, "stories", current)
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
  <div class="wrap post-body">
    {toc}
    <div class="prose">
      {body_html}
      {sources_block(lang, post)}
    </div>
  </div>
  <!-- AdSense: paste your in-article responsive unit here after approval. -->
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
    urls: list[tuple[str, str, str]] = []  # path, lastmod, changefreq
    for lang in LANG_BY:
        urls.append((page_path(lang, "home"), date.today().isoformat(), "weekly"))
        urls.append((page_path(lang, "stories"), date.today().isoformat(), "weekly"))
        urls.append((page_path(lang, "about"), date.today().isoformat(), "monthly"))
        urls.append((page_path(lang, "contact"), date.today().isoformat(), "yearly"))
        urls.append((page_path(lang, "privacy"), date.today().isoformat(), "yearly"))
    entries = []
    for path, lastmod, freq in urls:
        if path in ("",) or path in (f"{l['dir']}/" for l in LANGS):
            alternates = [(code, page_path(code, "home")) for code in LANG_BY]
        elif path.endswith("stories/"):
            alternates = [(code, page_path(code, "stories")) for code in LANG_BY]
        elif path.endswith("about/"):
            alternates = [(code, page_path(code, "about")) for code in LANG_BY]
        elif path.endswith("contact/"):
            alternates = [(code, page_path(code, "contact")) for code in LANG_BY]
        elif path.endswith("privacy/"):
            alternates = [(code, page_path(code, "privacy")) for code in LANG_BY]
        else:
            alternates = [(code, page_path(code, "home")) for code in LANG_BY]
        entries.append(sitemap_entry(path, lastmod, freq, "0.8", alternates))
    for post in posts:
        lastmod = post["meta"].get("updated", post["date"])
        alts = [(code, page_path(code, "post", post["slug"])) for code in LANG_BY if post["tr"].get(code)]
        for code in post["tr"]:
            entries.append(sitemap_entry(page_path(code, "post", post["slug"]), lastmod, "monthly", "0.7", alts))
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
    for folder in ["stories", "about", "privacy", "contact", "ja", "zh", "es", "vi"]:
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
