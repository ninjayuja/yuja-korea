# Yuja's Korea

*Beyond the Tourist Trail. Discover the real Korea with a local friend.*

An independent, six-language travel guide to Korea — from Incheon Airport to every corner of the country. Static HTML built with a small Python script: no frameworks, no JavaScript, no external fonts.

**Site URL:** https://ninjayuja.github.io/yuja-korea/
**Languages:** English (root), 한국어 (`/ko/`), 日本語 (`/ja/`), 繁體中文 (`/zh/`), Español (`/es/`), Tiếng Việt (`/vi/`)

## What is here

```
index.html                  ← built English home (GitHub Pages serves the repo root)
stories/ about/ privacy/ contact/ ko/ ja/ zh/ es/ vi/
sitemap.xml  robots.txt  404.html  .nojekyll
assets/css/style.css
assets/img/*.jpg  favicon.svg
content/posts/<slug>/       meta.json + en.md ko.md ja.md zh.md es.md vi.md
content/pages/              about, privacy, contact and home intro, per language
site.json                   brand, base URL, slogan, UI strings, categories, official source registry
build.py                    builds every page, sitemap and robots.txt, then verifies links
add_post.py                 scaffolds a new post in all six languages
```

The generated pages live in the repository root so GitHub Pages can serve `main` / `(root)`.

## Build and preview

```bash
cd yuja-korea
python3 build.py           # build + verify every internal link and asset
python3 build.py --strict  # also fail if a published post is missing a language
python3 -m http.server 8000
# open http://localhost:8000
```

`build.py` has no third-party dependencies (Python 3.9+). It prints a warning list, checks every local `href`/`src`, every `hreflang` target and `x-default`, parses every JSON-LD block, compares `canonical` with `og:url`, and exits non-zero if anything is broken.

## Adding a post

Every post is a folder with one Markdown file per language and a `meta.json`:

```bash
python3 add_post.py new \
  --slug namhae-in-winter \
  --title-en "Namhae in Winter: Yuja, Empty Beaches and Warm Soup" \
  --title-ko "겨울 남해, 유자와 빈 해변과 따뜻한 국밥" \
  --description-en "Why the south coast is at its best when the crowds are gone." \
  --date 2026-12-10 \
  --hero assets/img/daraengi.jpg \
  --category hidden-places \
  --draft-ko ~/drafts/namhae-winter.ko.md
```

This creates drafts in all six languages (`status: draft`) and saves the Korean draft as `source.ko.md`. Drafts are **never** built, so you can work without publishing half a page.

1. Translate each file in `content/posts/<slug>/<lang>.md`, in natural language — not word-for-word.
2. Set `status: "published"` in the languages that are ready (or run `python3 add_post.py publish <slug> --langs en,ko`).
3. Run `python3 build.py`.
4. Commit and push.

Useful commands:

```bash
python3 add_post.py status              # what is drafted / published / missing
python3 add_post.py publish <slug>      # publish all ready languages
```

### Front matter

```yaml
---
title: "..."
description: "..."
lang: en
category: hidden-places      # arrival | hidden-places | food
status: published            # draft is skipped by the build
hero: assets/img/foo.jpg
hero_alt: "..."
caption: "..."               # shown under the hero image
credit: "Photo: ... / CC0"
updated: 2026-12-10
---
```

`meta.json` carries the editorial metadata that is not per language:

```json
{
  "slug": "namhae-in-winter",
  "date": "2026-12-10",
  "updated": "2026-12-10",
  "hero": "assets/img/daraengi.jpg",
  "guide_type": "research",
  "verified": "2026-12-10",
  "sources": [
    {"key": "darangi", "title": "Korea Heritage Service — Terraced Paddy Fields of Gacheon Village"}
  ]
}
```

- `guide_type` is `research` (research-based guide) or `visited` (first-hand visit review). The badge appears on cards and article headers in every language. **Never** mark a page `visited` unless the visit actually happened.
- `verified` is the date every fare, timetable, opening hour and historical claim was last checked. It is printed in the article header and in the sources block.
- `sources` lists the official sources; `key` points at a URL in `site.json` → `sources`, so a domain or deep-link change is made in one place.

Inside the body you can use normal Markdown (headings, lists, tables, blockquotes, images) plus these tokens, which are resolved per language:

| Token | Becomes |
|---|---|
| `{{post:slug}}` | link to that post in the current language |
| `{{about}}` `{{stories}}` `{{contact}}` `{{privacy}}` `{{home}}` | link to that page |
| `{{asset:file.jpg}}` | relative path to `assets/img/file.jpg` |
| `{{src:key}}` | the official URL registered under `site.json` → `sources[key]` |
| `{{github}}` `{{year}}` `{{site}}` | site metadata |

## Deploying (GitHub Pages)

1. Push to `main`.
2. GitHub → **Settings → Pages → Build and deployment**.
3. Source: **Deploy from a branch**; Branch: **main**; Folder: **/ (root)**; **Save**.
4. Wait for the deployment; the site appears at `https://<user>.github.io/yuja-korea/`.

`.nojekyll` is included, so folders and files are served as-is. If you connect a custom domain, add a `CNAME` file and change `base_url` in `site.json` to the new address, then rebuild.

> `base_url` currently is `https://ninjayuja.github.io/yuja-korea`. Every canonical URL, `hreflang`, Open Graph URL and sitemap entry uses it; update it before applying to AdSense.

## SEO / AdSense checklist

Already in place:

- per-language `<title>`, meta description, canonical, Open Graph and Twitter cards;
- reciprocal `hreflang` for all six languages plus `x-default`;
- JSON-LD: `WebSite`, `Person`, `AboutPage`, `BlogPosting`, `BreadcrumbList`, `CollectionPage`;
- `sitemap.xml` with `xhtml:link` alternates, `robots.txt`, `.nojekyll`, custom `404.html`;
- guide-type badges and dated verification blocks with links to official sources, plus `citation` in the article JSON-LD;
- About, Contact and Privacy pages (AdSense expects all three), original long-form content;
- clean, mobile-first layout with no pop-ups, no auto-playing media, no clutter.

Before applying:

1. Update `base_url` and push.
2. Replace the placeholder contact route if you want an email address: set `"contact_email"` in `site.json` (empty currently → the Contact page points to GitHub issues).
3. Submit `sitemap.xml` in Google Search Console.

After approval:

1. Create `ads.txt` in the repo root with `google.com, pub-XXXXXXXX, DIRECT, f08c47fec0942fa0`.
2. Paste your ad unit where the two comments say `<!-- AdSense: ... -->` (near the end of the home page and after the article body in `build.py`).
3. Rebuild. The layout already leaves clean space around both positions.
4. If you show personalised ads to visitors in the EEA or UK, add a Google-certified consent management platform (CMP) or consent banner before serving ads.

## Design notes

- Palette: warm paper `#fbf7ee`, celadon `#52705f`, yuja gold `#e9a83b`.
- Type: system serif stack for display (Iowan/Palatino/Georgia, then Hiragino Mincho/Yu Mincho/Songti/Noto Serif), system sans for body. No webfonts, so first paint is immediate.
- Single CSS file, zero JavaScript.
- CJK headings use `word-break: keep-all` so Japanese and Chinese lines break at punctuation instead of mid-word.
- Text colours meet WCAG AA contrast on the paper background; the layout has visible focus styles, a skip link and reduced-motion support.

## Photography

All photographs are licensed, credited in the page captions and stored locally (no hotlinking).

| File | Source | Author | Licence |
|---|---|---|---|
| `airport-sunrise.jpg` | [Sunset view from an airplane window above the clouds](https://commons.wikimedia.org/wiki/File:Sunset_view_from_an_airplane_window_above_the_clouds.jpg) | Salwa Farwaneh Dameh | CC0 |
| `daraengi.jpg` | [Gacheon Daraengi Village, Namhae](https://commons.wikimedia.org/wiki/File:Gacheon_Daraengi_Village,_Namhae_on_September_1st,_2019.jpg) | Choi2451 | CC0 |
| `german-village.jpg` | [View of German Village in Namhae](https://commons.wikimedia.org/wiki/File:View_of_German_Village_in_Namhae,_South_Korea.jpg) | Choi2451 | CC0 |
| `yuja.jpg` | [Yuzu oranges](https://commons.wikimedia.org/wiki/File:Yuzu_oranges_(6459456959).jpg) | Nikita (Russian Federation) | CC BY 2.0 |
| `hero-namhae.jpg` | [Namhae Island](https://commons.wikimedia.org/wiki/File:Namhae_Island.jpg) | Live Studio | KOGL Type 1 (공공누리 제1유형) |

If you replace an image, update the caption/credit in the post front matter and this table.

## Editorial rules

1. Only publish content the site owner has approved; never invent personal experiences, conversations, personality traits or dog behaviour.
2. Ninja is a female American Bully; Yuja is a female Bichon Frise. They are never both described as small dogs.
3. Fares, entry rules, bus and train times, opening hours and historical facts must be checked against official sources, with the verification date and clickable source links shown in the article (all six languages).
4. Research-based guides and first-hand visit reviews are labelled differently (`guide_type`), everywhere.
5. When a claim cannot be verified, remove it or say plainly that the listing is inconsistent — do not smooth it over.

Prices, fares and timetables were checked on **4 December 2026** (AREX, Seoul Metropolitan Government, K-ETA/e-Arrival Card, Korea Heritage Service, Korea Tourism Organization, German Village, Bustago). They change; re-check before each major update and bump `updated` and `verified`.
- Category names are translated in `site.json` → `categories`.

## Licence

Code (`build.py`, `add_post.py`, CSS) is MIT. Text and photographs remain © their authors; photographs are used under the licences listed above.
