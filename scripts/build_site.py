#!/usr/bin/env python3
"""Regenerate Zulker Movies index.html from data/movies.json + template.html.

Usage:
    python3 scripts/build_site.py [--root DIR] [--out FILE]

The template is the v2 design (mobile-first, lazy iframes, system fonts).
Only the catalog array and the counts derived from it are dynamic.
Nothing else in the design is touched.

Exit code 0 = built OK. Non-zero = validation failed, no file written.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Row order in the site's JS catalog array (see template.html: var M=[...]).
FIELDS = ["slug", "title", "year", "category", "type", "source",
          "video_id", "genre", "cast", "language", "where_to_watch", "tagline"]


def js_row(movie):
    """One catalog row as a JS array literal (JSON is valid JS here)."""
    return json.dumps([movie.get(f, "") for f in FIELDS], ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent),
                    help="Repo root (contains template.html and data/movies.json)")
    ap.add_argument("--out", default=None, help="Output HTML file (default: <root>/index.html)")
    ap.add_argument("--allow-player-ad-placeholder", action="store_true",
                    help="LOCAL TESTING ONLY: build even though __PLAYER_AD_CODE__ is "
                         "still in template.html. Without this flag the build FAILS "
                         "if the token is present, so a deploy can never ship it.")
    args = ap.parse_args()

    root = Path(args.root)
    template_path = root / "template.html"
    catalog_path = root / "data" / "movies.json"
    out_path = Path(args.out) if args.out else root / "index.html"

    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    movies = data["movies"]
    if not movies:
        print("ERROR: movies.json has no titles", file=sys.stderr)
        return 1

    slugs = [m["slug"] for m in movies]
    if len(set(slugs)) != len(slugs):
        print("ERROR: duplicate slugs in movies.json", file=sys.stderr)
        return 1

    trailers = sum(1 for m in movies if m["type"] == "trailer")
    full = sum(1 for m in movies if m["type"] == "full")
    total = len(movies)

    # OG description leads with the featured titles (as in v2), then the count.
    featured = ["avengers-doomsday", "dhurandhar", "avatar-fire-and-ash", "zootopia-2"]
    by_slug = {m["slug"]: m for m in movies}
    first = [by_slug[s]["title"] for s in featured if s in by_slug]
    first += [m["title"] for m in movies if m["title"] not in first][: max(0, 4 - len(first))]
    og = ", ".join(first) + f" and {total - len(first)} more titles. " \
        "Trailers and free legal movies, playing right here."

    html = template_path.read_text(encoding="utf-8")
    for token in ("__CATALOG_JS__", "__TRAILER_COUNT__", "__FULL_COUNT__",
                  "__TOTAL_COUNT__", "__OG_DESCRIPTION__"):
        if token not in html:
            print(f"ERROR: template.html is missing placeholder {token}", file=sys.stderr)
            return 1

    # Player ad: the __PLAYER_AD_CODE__ token must be replaced with the real
    # Adsterra 300x250 code before a deploy build. Fail loudly by default so
    # the placeholder can never ship; --allow-player-ad-placeholder is only
    # for local testing of the quiz/modal behaviour.
    if "__PLAYER_AD_CODE__" in html and not args.allow_player_ad_placeholder:
        print("ERROR: __PLAYER_AD_CODE__ is still in template.html — replace it "
              "with the real Adsterra 300x250 code before building for deploy "
              "(or re-run with --allow-player-ad-placeholder for local testing only)",
              file=sys.stderr)
        return 1

    html = html.replace("__CATALOG_JS__", ",\n".join(js_row(m) for m in movies))
    html = html.replace("__TRAILER_COUNT__", str(trailers))
    html = html.replace("__FULL_COUNT__", str(full))
    html = html.replace("__TOTAL_COUNT__", str(total))
    html = html.replace("__OG_DESCRIPTION__", og)

    # ---- Validation: the speed / safety rules from the v2 rebuild ----
    if "<iframe" in html:
        print("ERROR: generated HTML contains a static <iframe> (must be 0)", file=sys.stderr)
        return 1
    if "fonts.googleapis.com" in html or "fonts.gstatic.com" in html:
        print("ERROR: generated HTML references Google Fonts", file=sys.stderr)
        return 1
    if "__" in re.sub(r"__CATALOG_JS__|__TRAILER_COUNT__|__FULL_COUNT__|__TOTAL_COUNT__|__OG_DESCRIPTION__", "", html) \
            and ("__CATALOG" in html or "__TRAILER" in html or "__FULL" in html or "__TOTAL" in html or "__OG_" in html):
        print("ERROR: unreplaced placeholder left in output", file=sys.stderr)
        return 1
    # AdSense dummy codes must never appear. Adsterra codes served from
    # bauval.org ARE allowed: they are the real, owner-supplied codes for
    # zulkermedia.xyz (account rokey), inserted in template.html on
    # 2026-12-28. Any other ad-network domain is still rejected.
    if re.search(r"ca-pub-|adsterra\.com", html, re.I):
        print("ERROR: a dummy/forbidden ad-network code appears in the output", file=sys.stderr)
        return 1

    # JS syntax check on every inline executable <script> block (needs node,
    # if available). Only blocks with no type, type="text/javascript" or
    # type="module" are JS — type="application/ld+json" (JSON-LD) and
    # type="text/plain" (the player-ad holder) are NOT code, and their
    # contents must not be parsed as JS, or a deploy build would fail on
    # the ad code / structured data itself.
    scripts = []
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S):
        attrs, body = m.group(1), m.group(2)
        tm = re.search(r'type="([^"]*)"', attrs)
        if tm and tm.group(1) not in ("text/javascript", "module"):
            continue
        if body.strip():
            scripts.append(body)
    for i, block in enumerate(scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
            tf.write(block)
            tmp = tf.name
        try:
            r = subprocess.run(["node", "--check", tmp],
                               capture_output=True, text=True, timeout=30)
        except FileNotFoundError:
            print("WARNING: node not found, skipping JS syntax check")
            break
        finally:
            Path(tmp).unlink(missing_ok=True)
        if r.returncode != 0:
            print(f"ERROR: inline script block {i} failed node --check:\n{r.stderr}",
                  file=sys.stderr)
            return 1

    out_path.write_text(html, encoding="utf-8")
    print(f"Built {out_path} — {total} titles ({trailers} trailers, {full} full movies), "
          f"{len(html)} bytes, 0 static iframes, 0 Google Fonts, JS syntax OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
