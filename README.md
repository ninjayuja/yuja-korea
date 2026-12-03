# Yuja's Korea

*Beyond the Tourist Trail. Discover the real Korea with a local friend.*
*From Incheon Airport to every hidden corner of Korea.*

An independent, six-language travel guide to Korea. Static HTML built with a small Python script: no frameworks, no webfonts, and one ~150-line script for the copy buttons and the trip filters.

**Site URL:** https://ninjayuja.github.io/yuja-korea/
**Languages:** English (root), 한국어 (`/ko/`), 日本語 (`/ja/`), 繁體中文 (`/zh/`), Español (`/es/`), Tiếng Việt (`/vi/`)

## What is here

```
index.html                  ← built English home (GitHub Pages serves the repo root)
start-here/ plan-your-trip/ explore-korea/ hidden-korea/ dont-miss-korea/
taste-korea/ korea-by-season/ travel-essentials/ yujas-diary/ about/
stories/ privacy/ contact/ ko/ ja/ zh/ es/ vi/
sitemap.xml  robots.txt  404.html  .nojekyll
assets/css/style.css
assets/js/site.js           copy buttons, duration/style filters, menu behaviour
assets/img/*.jpg  favicon.svg
content/posts/<slug>/       meta.json + en.md ko.md ja.md zh.md es.md vi.md
content/pages/              about, privacy, contact and home intro, per language
site.json                   brand, base URL, slogans, sections, durations, styles,
                            UI strings, categories, official source registry, GA4/SNS ids
build.py                    builds every page, sitemap and robots.txt, then verifies links
add_post.py                 scaffolds a new post in all six languages
```

The generated pages live in the repository root so GitHub Pages can serve `main` / `(root)`.

## The ten sections

The menu and every category page come from `site.json` → `sections`. Each section names its own path, and the same ten entries feed the header menu, the home-page grid and the footer.

| # | Section | Path | Guides in it today |
|---|---|---|---|
| 01 | Start Here | `/start-here/` | Incheon Airport, day one |
| 02 | Plan Your Trip | `/plan-your-trip/` | the filter hub (all published guides, by length and style) |
| 03 | Explore Korea | `/explore-korea/` | Namhae, Yeongjong Island |
| 04 | Hidden Korea | `/hidden-korea/` | Namhae, Yeongjong Island |
| 05 | Don't Miss Korea | `/dont-miss-korea/` | Yeongjong Island |
| 06 | Taste Korea | `/taste-korea/` | — coming soon |
| 07 | Korea by Season | `/korea-by-season/` | — coming soon |
| 08 | Travel Essentials | `/travel-essentials/` | Incheon Airport, day one |
| 09 | Yuja's Diary | `/yujas-diary/` | — coming soon |
| 10 | About Yuja | `/about/` | the About page |

A post joins a section through `meta.json` → `sections` (a list, so one guide can sit in two shelves). A section with no published guide shows its purpose and a plain "Approved guides coming soon" notice — the build never invents an article to fill it.

### Trip lengths and travel styles

`site.json` defines 14 durations (`airport-transit` … `long-term`) and 14 styles (`solo` … `nature-healing`), each translated into all six languages. Posts list the keys they match in `meta.json`; `/stories/` and `/plan-your-trip/` render them as filter chips. Filters combine (one length **and** one style), show a live count, and are pure progressive enhancement — with JavaScript off, every guide is simply listed.

## Build and preview

```bash
cd yuja-korea
python3 build.py           # build + verify every internal link and asset
python3 build.py --strict  # also fail if a published post is missing a language
python3 -m http.server 8000
# open http://localhost:8000
```

`build.py` has no third-party dependencies (Python 3.9+). It prints a warning list and exits non-zero if anything is broken: local `href`/`src` targets, every `hreflang` target and `x-default`, JSON-LD that does not parse, `canonical` differing from `og:url`, a missing section page, a menu that lost one of the ten links, a copy button with no text, or a filter chip / card tag pointing at an unknown duration or style.

## Adding a post

Every post is a folder with one Markdown file per language and a `meta.json`:

```bash
python3 add_post.py new \
  --slug namhae-in-winter \
  --title-en "Namhae in Winter: Empty Beaches and Warm Soup" \
  --title-ko "겨울 남해, 빈 해변과 따뜻한 국밥" \
  --description-en "Why the south coast is at its best when the crowds are gone." \
  --date 2026-12-10 \
  --hero assets/img/daraengi.jpg \
  --category hidden-places \
  --section explore-korea --section korea-by-season \
  --duration 2n3d --style foodie --style nature-healing \
  --hashtag "Namhae" --hashtag "Korea winter" \
  --draft-ko ~/drafts/namhae-winter.ko.md
```

This creates drafts in all six languages (`status: draft`) with the section, duration, style and SNS metadata already filled in, and saves the Korean draft as `source.ko.md`. Drafts are **never** built, so you can work without publishing half a page.

1. Translate each file in `content/posts/<slug>/<lang>.md`, in natural language — not word-for-word.
2. Fill in `meta.json`: `facts`, `copy_card`, `sources`, `verified`.
3. Set `status: "published"` in the languages that are ready (or run `python3 add_post.py publish <slug> --langs en,ko`).
4. Run `python3 build.py`.
5. Commit and push.

Useful commands:

```bash
python3 add_post.py status              # what is drafted / published / missing
python3 add_post.py publish <slug>      # publish all ready languages
```

### Front matter (per language)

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

### meta.json (editorial metadata, not per language)

```json
{
  "slug": "namhae-in-winter",
  "date": "2026-12-10",
  "updated": "2026-12-10",
  "hero": "assets/img/daraengi.jpg",
  "guide_type": "research",
  "verified": "2026-12-10",
  "sections": ["explore-korea", "korea-by-season"],
  "durations": ["1n2d", "2n3d"],
  "styles": ["couple", "foodie", "public-transit"],
  "sources": [
    {"key": "darangi", "title": "Korea Heritage Service — Terraced Paddy Fields of Gacheon Village"}
  ],
  "facts": {
    "last_modified": "2026-12-10",
    "verified": "2026-12-10",
    "difficulty": "easy",
    "best_season": {"en": "Winter for yuja, spring for anchovies", "ko": "유자는 겨울, 멸치는 봄"},
    "solo_dining": {"en": "Yes — sets are served for one", "ko": "가능 — 1인 세트가 있습니다"},
    "cost": {
      "items": [
        {"key": "transit", "value": "₩84,000", "note": {"en": "return from Seoul"}},
        {"key": "food", "value": "₩35,000–50,000"},
        {"key": "lodging", "value": "₩80,000–150,000"},
        {"key": "total", "value": "₩200,000–290,000", "note": {"en": "per person, 2 days"}}
      ],
      "note": {"en": "Estimates at 2026 prices."}
    },
    "hours": {"en": "Boriam 03:30–20:00"},
    "closed": {"en": "Paedok Hall on Tuesdays"},
    "notes": [{"en": "County buses are infrequent — ask for the return time."}],
    "map": {"url": "https://map.naver.com/p/search/...", "label": {"en": "Daraengi Village"}},
    "related": ["incheon-airport-day-one"]
  },
  "copy_card": {
    "address": "경상남도 남해군 남면 남면로679번길 21 가천 다랭이마을",
    "address_note": {"en": "Parking: 남면로 702"},
    "phrases": [
      {"kind": "taxi", "ko": "가천 다랭이마을 제1주차장으로 가주세요"},
      {"kind": "order", "ko": "멸치쌈밥 한 명분 주세요"},
      {"kind": "ask", "ko": "보리암 가는 버스는 어디서 타요?"}
    ]
  },
  "sns": {
    "threads": "",
    "instagram": "",
    "pinterest": "",
    "hashtags": ["Namhae", "Korea hidden gems"],
    "share_image": "assets/img/daraengi.jpg"
  }
}
```

- `guide_type` is `research` (research-based guide), `visited` (first-hand visit review) or `mixed` (lived or stayed there, with the practical details checked against official sources). The badge appears on cards and article headers in every language. **Never** mark a page `visited` unless the visit actually happened.
- `verified` is the date every fare, timetable, opening hour and historical claim was last checked. It is printed in the article header, the "At a glance" panel and the sources block.
- `facts` renders the “At a glance” panel: duration, season, difficulty, solo dining (`혼밥`), estimated cost, hours, closed days, notes, one map link or a `maps` list (several Naver Map links), related guides, and the checked/updated dates. Every text value may be a plain string (used for all languages) or an object keyed by language code. `difficulty` is a key: `easy`, `moderate`, `involved`.
- `copy_card` renders the Korean address and phrase card with one-click copy buttons. Phrase `kind` is one of `taxi`, `order`, `ticket`, `ask`, `hotel`, `luggage` (labels are translated in `site.json` → `ui`).
- `sns` feeds the share row (Threads, Pinterest, X, Instagram when a profile URL is set), the `article:tag` meta tags, `keywords` in the article JSON-LD, and the share image.
- `sources` lists the official sources; `key` points at a URL in `site.json` → `sources`, so a domain or deep-link change is made in one place.

Inside the body you can use normal Markdown (headings, lists, tables, blockquotes, images) plus these tokens, which are resolved per language:

| Token | Becomes |
|---|---|
| `{{post:slug}}` | link to that post in the current language |
| `{{section:start-here}}` | link to that section page in the current language |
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

> `base_url` is single-sourced: every canonical URL, `hreflang`, Open Graph URL, JSON-LD id and sitemap entry uses it. Change it once and rebuild — that is all a move to a custom domain, Cloudflare Pages or Netlify needs.

## SEO, analytics and AdSense

Already in place:

- per-language `<title>`, meta description, canonical, Open Graph and Twitter cards;
- reciprocal `hreflang` for all six languages plus `x-default`, on pages and in the sitemap;
- JSON-LD: `WebSite`, `Person`, `AboutPage`, `BlogPosting` (with `citation`, `keywords`, `dateModified`), `BreadcrumbList`, `CollectionPage` + `ItemList` for every section;
- `sitemap.xml` with `xhtml:link` alternates, `robots.txt`, `.nojekyll`, custom `404.html`;
- guide-type badges, dated verification blocks and an “At a glance” fact panel with the cost breakdown;
- About, Contact and Privacy pages (AdSense expects all three), original long-form content;
- clean, mobile-first layout with no pop-ups, no auto-playing media, no clutter.

Analytics and Search Console stay switched off until an id is filled in:

```json
"ga4_id": "",                          // e.g. "G-XXXXXXXXXX" → GA4 tag injected
"search_console_verification": ""      // → <meta name="google-site-verification">
```

Before applying:

1. Update `base_url` (if moving off GitHub Pages) and push.
2. Set `contact_email` in `site.json` if you want a real address (empty → the Contact page points to GitHub issues).
3. Submit `sitemap.xml` in Google Search Console and paste the verification string into `search_console_verification`.
4. Add the GA4 id once the property exists.

After AdSense approval:

1. Create `ads.txt` in the repo root with `google.com, pub-XXXXXXXX, DIRECT, f08c47fec0942fa0`.
2. Paste your ad unit where the two comments say `<!-- AdSense: ... -->` (near the end of the home page and after the article body in `build.py`).
3. Rebuild. The layout already leaves clean space around both positions.
4. If you show personalised ads to visitors in the EEA or UK, add a Google-certified consent management platform (CMP) or consent banner before serving ads.

## Design notes

- Palette: warm paper `#fbf7ee`, celadon `#52705f`, yuja gold `#e9a83b`.
- Type: system serif stack for display (Iowan/Palatino/Georgia, then Hiragino Mincho/Yu Mincho/Songti/Noto Serif), system sans for body. No webfonts, so first paint is immediate.
- Single CSS file. The only JavaScript is `assets/js/site.js`: copy feedback, the duration/style filters, and closing the menu on an outside click or Escape. The menu itself is a native `<details>`, so it works without it.
- The ten-section menu is a wide panel on desktop and a single column under 820px; the header keeps only Guides, Menu and About, so nothing wraps.
- CJK headings use `word-break: keep-all` so Japanese and Chinese lines break at punctuation instead of mid-word.
- Text colours meet WCAG AA contrast on the paper background; the layout has visible focus styles, a skip link, `aria-pressed` filter chips, a polite live region for “Copied!”, and reduced-motion support.

## Photography

All photographs are licensed, credited in the page captions and stored locally (no hotlinking).

| File | Source | Author | Licence |
|---|---|---|---|
| `airport-sunrise.jpg` | [Sunset view from an airplane window above the clouds](https://commons.wikimedia.org/wiki/File:Sunset_view_from_an_airplane_window_above_the_clouds.jpg) | Salwa Farwaneh Dameh | CC0 |
| `daraengi.jpg` | [Gacheon Daraengi Village, Namhae](https://commons.wikimedia.org/wiki/File:Gacheon_Daraengi_Village,_Namhae_on_September_1st,_2019.jpg) | Choi2451 | CC0 |
| `german-village.jpg` | [View of German Village in Namhae](https://commons.wikimedia.org/wiki/File:View_of_German_Village_in_Namhae,_South_Korea.jpg) | Choi2451 | CC0 |
| `yuja.jpg` | [Yuzu oranges](https://commons.wikimedia.org/wiki/File:Yuzu_oranges_(6459456959).jpg) | Nikita (Russian Federation) | CC BY 2.0 |
| `hero-namhae.jpg` | [Namhae Island](https://commons.wikimedia.org/wiki/File:Namhae_Island.jpg) | Live Studio | KOGL Type 1 (공공누리 제1유형) |
| `yeongjong/yeongjong-hero-sunset-plane.jpg` | [In For Landing](https://commons.wikimedia.org/wiki/File:In_For_Landing_(191942727).jpeg) | Mathew Schwartz | CC BY 3.0 |
| `yeongjong/yeongjong-airport-aerial.jpg` | [Aerial View of Incheon International Airport](https://commons.wikimedia.org/wiki/File:202403_Aerial_View_of_Incheon_International_Airport.jpg) | MNXANL | CC BY-SA 4.0 |
| `yeongjong/cheongna-haneul-bridge.jpg` | [The 3rd Landing Bridge (Incheon)](https://commons.wikimedia.org/wiki/File:The_3rd_Landing_Bridge(Incheon)_(Highest_bridge_observatory_on_sea).jpg) | Lee Jeong-woo / Ministry of Culture, Sports and Tourism | CC BY-SA 4.0 |
| `yeongjong/yeongjong-tidal-flat-sunset.jpg` | [Flying Home For The Night](https://commons.wikimedia.org/wiki/File:Flying_Home_For_The_Night_(191807175).jpeg) | Mathew Schwartz | CC BY 3.0 |
| `yeongjong/yeongjong-airport-morning.jpg` | [Sunrise Of](https://commons.wikimedia.org/wiki/File:Sunrise_Of_(52125222).jpeg) | Yanfeng Zhao | CC BY 3.0 |

If you replace an image, update the caption/credit in the post front matter and this table.

## Editorial rules

1. Only publish content the site owner has approved; never invent personal experiences, conversations, personality traits or dog behaviour.
2. Ninja is a female American Bully; Yuja is a female Bichon Frise. They are never both described as small dogs.
3. Fares, entry rules, bus and train times, opening hours and historical facts must be checked against official sources, with the verification date and clickable source links shown in the article (all six languages).
4. Research-based guides and first-hand visit reviews are labelled differently (`guide_type`), everywhere.
5. When a claim cannot be verified, remove it or say plainly that the listing is inconsistent — do not smooth it over.
6. A section with no approved guide says so. Never publish an unapproved article to fill a shelf.
7. Estimates in the fact panel say they are estimates, with the year they are priced at.

Prices, fares and timetables were checked on **4 December 2026** (AREX, Seoul Metropolitan Government, K-ETA/e-Arrival Card, Korea Heritage Service, Korea Tourism Organization, German Village, Bustago). They change; re-check before each major update and bump `updated` and `verified`.
- Category names are translated in `site.json` → `categories`; section names, decks and purposes in `site.json` → `sections`.

## Licence

Code (`build.py`, `add_post.py`, CSS, JS) is MIT. Text and photographs remain © their authors; photographs are used under the licences listed above.
