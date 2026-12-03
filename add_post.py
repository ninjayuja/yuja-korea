#!/usr/bin/env python3
"""Add and manage posts for Yuja's Korea.

The site publishes six languages: en, ko, ja, zh, es, vi. New posts are created
as drafts in every language, filled in, then published. Drafts are never built.

Each post also carries the V1.0 editorial metadata in meta.json: which of the
ten sections it belongs to, its trip durations and travel styles (used by the
filters), its structured travel facts (season, difficulty, cost, hours), the
Korean address/phrase copy card, and its SNS hashtags.

Examples
--------
Create a post from a Korean draft:

    python3 add_post.py new \
        --slug namhae-in-winter \
        --title-en "Namhae in Winter: Yuja, Empty Beaches and Warm Soup" \
        --title-ko "겨울 남해, 유자와 빈 해변과 따뜻한 국밥" \
        --date 2026-12-10 \
        --hero assets/img/daraengi.jpg \
        --category hidden-places \
        --draft-ko ~/drafts/namhae-winter.ko.md

See what is still missing:

    python3 add_post.py status

Publish the versions that are ready:

    python3 add_post.py publish namhae-in-winter

Then rebuild the site:

    python3 build.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
LANGS = [lang["code"] for lang in SITE["languages"]]
DEFAULT = SITE["default_language"]
CATEGORIES = set(SITE.get("categories", {}))
SECTIONS = {s["key"] for s in SITE.get("sections", [])}
DURATIONS = {d["key"] for d in SITE.get("durations", [])}
STYLES = {s["key"] for s in SITE.get("styles", [])}
POSTS = CONTENT / "posts"

FRONT_MATTER_KEYS = ["title", "description", "lang", "category", "status",
                     "hero", "hero_alt", "caption", "credit", "updated"]


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    return re.sub(r"[\s-]+", "-", text).strip("-")[:60]


def read_front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    meta = {}
    for line in text[3:end].strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta


def write_front_matter(path: Path, meta: dict, body: str) -> None:
    lines = ["---"]
    for key in FRONT_MATTER_KEYS:
        if key in meta:
            value = str(meta[key]).replace('"', "'")
            lines.append(f'{key}: "{value}"')
    lines.append("---")
    path.write_text("\n".join(lines) + "\n\n" + body.strip() + "\n", encoding="utf-8")


def cmd_new(args: argparse.Namespace) -> int:
    slug = args.slug or slugify(args.title_en)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        print(f"Slug must be lowercase letters, numbers and hyphens: {slug!r}")
        return 1
    folder = POSTS / slug
    if folder.exists():
        print(f"Post already exists: {folder.relative_to(ROOT)}")
        return 1

    post_date = args.date or date.today().isoformat()
    hero = args.hero or "assets/img/hero-namhae.jpg"
    if not (ROOT / hero).exists():
        print(f"Warning: hero image not found: {hero}")

    folder.mkdir(parents=True)
    meta = {
        "slug": slug,
        "date": post_date,
        "updated": post_date,
        "hero": hero,
        "series": bool(args.series),
        "featured": False,
        "guide_type": "research",
        "verified": post_date,
        "sources": [],
        "sections": args.section or ["start-here"],
        "durations": args.duration or [],
        "styles": args.style or [],
        "facts": {"last_modified": post_date, "verified": post_date},
        "sns": {
            "threads": "",
            "instagram": "",
            "pinterest": "",
            "hashtags": args.hashtag or [],
            "share_image": args.share_image or hero,
        },
    }
    if args.title_ko:
        meta["title_ko"] = args.title_ko
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")

    source_note = ""
    if args.draft_ko:
        source = Path(args.draft_ko).expanduser()
        if not source.exists():
            print(f"Korean draft not found: {source}")
            return 1
        text = source.read_text(encoding="utf-8")
        (folder / "source.ko.md").write_text(text, encoding="utf-8")
        source_note = " The Korean draft is saved as source.ko.md."

    for lang in LANGS:
        title = args.title_en if lang == DEFAULT else f"TODO: {lang} title"
        description = (args.description_en if lang == DEFAULT and args.description_en
                       else f"TODO: {lang} description")
        fm = {
            "title": title,
            "description": description,
            "lang": lang,
            "category": args.category,
            "status": "draft",
            "hero": hero,
            "hero_alt": "" if lang == DEFAULT else f"TODO: {lang} alt text",
            "caption": "",
            "credit": "",
            "updated": post_date,
        }
        body = (f"<!-- {lang}: write the story here, then set status to published. -->\n\n"
                f"Write in natural {lang}, not a literal translation.\n")
        write_front_matter(folder / f"{lang}.md", fm, body)

    print(f"Created content/posts/{slug}/ with drafts in: {', '.join(LANGS)}.")
    print(source_note.strip())
    print("\nNext:")
    print(f"  1. Write each language in content/posts/{slug}/<lang>.md")
    print(f"  2. python3 add_post.py publish {slug}")
    print(f"  3. Fill meta.json: facts (season, difficulty, solo dining, cost, hours,")
    print( "     map, related), copy_card (Korean address + phrases), sources")
    print("  4. python3 build.py")
    print("  5. git add -A && git commit -m 'Add post: %s' && git push" % slug)
    return 0


def cmd_status(_: argparse.Namespace) -> int:
    if not POSTS.exists():
        print("No posts yet.")
        return 0
    for folder in sorted(POSTS.iterdir()):
        if not folder.is_dir() or not (folder / "meta.json").exists():
            continue
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        states = []
        for lang in LANGS:
            path = folder / f"{lang}.md"
            if not path.exists():
                states.append(f"{lang}:missing")
                continue
            fm = read_front_matter(path)
            state = fm.get("status", "published")
            if state == "published" and fm.get("title", "").startswith("TODO"):
                state = "needs-title"
            states.append(f"{lang}:{state}")
        print(f"{meta.get('slug', folder.name):34} {meta.get('date', '')}  " + "  ".join(states))
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    folder = POSTS / args.slug
    if not folder.is_dir():
        print(f"No such post: {args.slug}")
        return 1
    langs = LANGS if args.langs in ("all", "", None) else [x.strip() for x in args.langs.split(",")]
    changed = 0
    for lang in langs:
        if lang not in LANGS:
            print(f"Unknown language: {lang}")
            continue
        path = folder / f"{lang}.md"
        if not path.exists():
            print(f"  {lang}: file missing, skipped")
            continue
        text = path.read_text(encoding="utf-8")
        fm = read_front_matter(path)
        if fm.get("title", "").startswith("TODO") or fm.get("description", "").startswith("TODO"):
            print(f"  {lang}: title or description still a TODO, not published")
            continue
        body = text.split("\n---", 1)[-1]
        if "write the story here" in body or len(re.sub(r"\s+", "", body)) < 200:
            print(f"  {lang}: body is still a placeholder, not published")
            continue
        if 'status: "published"' in text:
            print(f"  {lang}: already published")
            continue
        text = re.sub(r'^status:\s*"?[^"\n]+"?\s*$', 'status: "published"', text, count=1, flags=re.M)
        path.write_text(text, encoding="utf-8")
        changed += 1
        print(f"  {lang}: published")
    print(f"Updated {changed} file(s). Run: python3 build.py")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage Yuja's Korea posts")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="create a new draft post in all languages")
    new.add_argument("--slug", help="URL slug (default: from --title-en)")
    new.add_argument("--title-en", required=True, help="English title")
    new.add_argument("--title-ko", help="Korean working title (kept in meta.json)")
    new.add_argument("--description-en", default="", help="English meta description")
    new.add_argument("--date", help="YYYY-MM-DD (default: today)")
    new.add_argument("--hero", help="hero image path, e.g. assets/img/foo.jpg")
    new.add_argument("--category", default="hidden-places",
                     help=f"one of: {', '.join(sorted(CATEGORIES))}")
    new.add_argument("--series", action="store_true", help="mark as part of the Follow Me Slowly series")
    new.add_argument("--draft-ko", help="path to a Korean draft to save as source.ko.md")
    new.add_argument("--section", action="append", choices=sorted(SECTIONS),
                     help="one of the ten sections (repeatable). Default: start-here")
    new.add_argument("--duration", action="append", choices=sorted(DURATIONS),
                     help="trip length key for the filters (repeatable)")
    new.add_argument("--style", action="append", choices=sorted(STYLES),
                     help="travel style key for the filters (repeatable)")
    new.add_argument("--hashtag", action="append", help="SNS hashtag (repeatable)")
    new.add_argument("--share-image", help="image for social sharing (default: --hero)")
    new.set_defaults(func=cmd_new)

    status = sub.add_parser("status", help="show translation status of every post")
    status.set_defaults(func=cmd_status)

    publish = sub.add_parser("publish", help="mark translated versions as published")
    publish.add_argument("slug")
    publish.add_argument("--langs", default="all", help="all or en,ko,ja,zh,es,vi")
    publish.set_defaults(func=cmd_publish)

    args = parser.parse_args()
    if args.command == "new" and args.category not in CATEGORIES:
        print(f"Unknown category: {args.category}. Use one of: {', '.join(sorted(CATEGORIES))}")
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
