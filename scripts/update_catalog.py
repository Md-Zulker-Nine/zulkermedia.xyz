#!/usr/bin/env python3
"""Daily auto-update for Zulker Movies (zulkermedia.xyz).

What it does, every run:
  1. Reads data/movies.json (the catalog) and data/seen_ids.json (dedupe list).
  2. Checks the official studio YouTube channels in data/sources.json via
     their public RSS feeds (NO API key needed). Optional: TMDB + YouTube
     Data API, only if TMDB_API_KEY / YOUTUBE_API_KEY are set as env vars
     (in GitHub Actions these come from repository secrets — never hardcoded).
  3. Keeps only videos published in the last --days days (default 7) whose
     title looks like an official trailer/teaser.
  4. Verifies EVERY candidate with YouTube oEmbed and checks the author is
     the expected official channel. Unverified = skipped, logged, never added.
  5. Appends at most --max-new (default 5) new trailers, newest first.
     Never deletes an existing title. Never touches the site design.
  6. Appends a dated entry to data/update-log.md.

Internet Archive: candidates are fetched and LOGGED ONLY — archive titles
are never auto-added, because public-domain status must be checked title
by title by a human.

Usage:
    python3 scripts/update_catalog.py [--root DIR] [--dry-run]
                                      [--days 7] [--max-new 5]
                                      [--sources PATH]
    --dry-run prints what WOULD happen and writes nothing.

Exit code is always 0 unless the catalog files themselves are unreadable:
a failed feed, a failed verification or a failed push must never break the
site — the run just logs it and moves on.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (compatible; ZulkerMovies-AutoUpdate/1.0; +https://zulkermedia.xyz/)"}
YOUTUBE_RSS = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
OEMBED = "https://www.youtube.com/oembed?url={url}&format=json"
ARCHIVE_API = ("https://archive.org/advancedsearch.php?"
               "q=collection%3Afeature_films+AND+year%3A%5B1920+TO+1965%5D"
               "&fl%5B%5D=identifier&fl%5B%5D=title&fl%5B%5D=year"
               "&rows=20&sort%5B%5D=addeddate+desc&output=json")

TRAILER_WORDS = ("trailer", "teaser", "first look", "official look",
                 "sneak peek", "trailer 2", "final trailer")
EXCLUDE_WORDS = ("behind the scenes", "bts", "making of", "interview",
                 "reaction", "unboxing", "gameplay", "featurette", "vlog",
                 "live", "premiere", "countdown", "shorts", "#shorts",
                 "short film", "fan made", "fan trailer", "concept trailer",
                 "leaked", "full movie", "full film", "watch online",
                 "download", "hindi dubbed", "explained", "review")


def fetch(url, retries=2, timeout=15):
    """GET with retries + backoff. Returns (status, bytes) or (None, b'').
    Kept short on purpose: YouTube RSS 503s are flaky, and a feed that
    fails today is simply retried by tomorrow's run — a slow run helps no one.
    """
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
            time.sleep(3 * (attempt + 1))
    return None, b""


def resolve_log_path(data_dir):
    """Return the log file to append to.

    Normally data/update-log.md. In the live repo that path is currently a
    FOLDER containing update-log.md (data/update-log.md/update-log.md) after
    a bad upload — appending to a directory would crash with
    IsADirectoryError. If the path is a directory, log a clear warning and
    fall back to data/update-log.txt instead of crashing.
    """
    log_path = data_dir / "update-log.md"
    if log_path.is_dir():
        print("WARNING: data/update-log.md is a directory in this repo "
              "(not a plain file) — writing the run log to "
              "data/update-log.txt instead.", file=sys.stderr)
        return data_dir / "update-log.txt"
    return log_path


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:60] or "untitled"


def parse_rss(xml_bytes):
    """Return list of {video_id, title, published(datetime), duration_s|None}."""
    ns = {"atom": "http://www.w3.org/2005/Atom",
          "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    out = []
    for entry in root.findall("atom:entry", ns):
        vid = entry.findtext("yt:videoId", None, ns)
        title = entry.findtext("atom:title", "", ns)
        pub = entry.findtext("atom:published", "", ns)
        if not vid or not title:
            continue
        try:
            published = datetime.datetime.fromisoformat(pub.replace("Z", "+00:00"))
        except ValueError:
            continue
        dur = None
        content = entry.find("media:group/media:content", ns)
        if content is not None and content.get("duration"):
            try:
                dur = int(content.get("duration"))
            except ValueError:
                dur = None
        out.append({"video_id": vid, "title": title.strip(),
                    "published": published, "duration_s": dur})
    return out


def looks_like_trailer(title):
    t = title.lower()
    if any(w in t for w in EXCLUDE_WORDS):
        return False, "title matches exclude list"
    if not any(w in t for w in TRAILER_WORDS):
        return False, "title has no trailer/teaser keyword"
    return True, ""


def verify_oembed(video_id, expected_author):
    """True only if oEmbed says the video exists AND the author matches."""
    url = OEMBED.format(url=urllib.parse.quote(
        f"https://www.youtube.com/watch?v={video_id}", safe=""))
    status, body = fetch(url, retries=2)
    if status != 200:
        return False, f"oEmbed HTTP {status}"
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return False, "oEmbed returned bad JSON"
    author = data.get("author_name", "")
    exp = expected_author.lower()
    if exp not in author.lower() and author.lower() not in exp:
        return False, f"oEmbed author is '{author}', expected '{expected_author}'"
    return True, data.get("title", "")


def verify_oembed_any_official(video_id, allowed_authors):
    """For TMDB candidates (channel unknown): accept only if the oEmbed
    author is one of the known official studio channels."""
    url = OEMBED.format(url=urllib.parse.quote(
        f"https://www.youtube.com/watch?v={video_id}", safe=""))
    status, body = fetch(url, retries=2)
    if status != 200:
        return False, f"oEmbed HTTP {status}", None
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return False, "oEmbed returned bad JSON", None
    author = data.get("author_name", "")
    for name in allowed_authors:
        if name.lower() in author.lower() or author.lower() in name.lower():
            return True, data.get("title", ""), name
    return False, f"oEmbed author '{author}' is not a known official channel", None


def clean_title(raw):
    """Strip ' | Official Trailer', ' (Official Trailer)' etc. for the catalog title."""
    t = re.sub(r"\s*[|\-–—]\s*(official\s+)?(trailer|teaser).*?$", "", raw, flags=re.I)
    t = re.sub(r"\s*\((official\s+)?(trailer|teaser)[^)]*\)\s*$", "", t, flags=re.I)
    return t.strip() or raw.strip()


def fetch_tmdb_upcoming(api_key, log):
    """Optional TMDB source. Returns candidate YouTube video ids (title, year)."""
    out = []
    url = (f"https://api.themoviedb.org/3/movie/upcoming?api_key={api_key}"
           f"&language=en-US&page=1")
    status, body = fetch(url, retries=2)
    if status != 200:
        log.append(f"TMDB: upcoming list failed (HTTP {status}) — skipped")
        return out
    try:
        movies = json.loads(body).get("results", [])[:8]
    except json.JSONDecodeError:
        log.append("TMDB: bad JSON — skipped")
        return out
    for mv in movies:
        vurl = (f"https://api.themoviedb.org/3/movie/{mv['id']}/videos"
                f"?api_key={api_key}&language=en-US")
        s2, b2 = fetch(vurl, retries=2)
        if s2 != 200:
            continue
        try:
            videos = json.loads(b2).get("results", [])
        except json.JSONDecodeError:
            continue
        for v in videos:
            if v.get("site") == "YouTube" and v.get("type") in ("Trailer", "Teaser"):
                out.append({"video_id": v["key"],
                            "title": f"{mv.get('title', '')} | Official Trailer",
                            "year": (mv.get("release_date") or "")[:4] or None,
                            "tmdb_title": mv.get("title", "")})
                break
    return out


def fetch_youtube_api(api_key, channels, since, log):
    """Optional YouTube Data API source (more reliable than RSS under rate limits)."""
    out = []
    since_iso = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    for ch in channels:
        url = ("https://www.googleapis.com/youtube/v3/search?part=snippet"
               f"&channelId={ch['channel_id']}&publishedAfter={since_iso}"
               "&maxResults=10&order=date&type=video"
               f"&key={api_key}")
        status, body = fetch(url, retries=2)
        if status != 200:
            log.append(f"YouTube API: {ch['name']} failed (HTTP {status}) — skipped")
            continue
        try:
            items = json.loads(body).get("items", [])
        except json.JSONDecodeError:
            continue
        for it in items:
            sn = it.get("snippet", {})
            vid = (it.get("id") or {}).get("videoId")
            if not vid:
                continue
            try:
                pub = datetime.datetime.fromisoformat(
                    sn.get("publishedAt", "").replace("Z", "+00:00"))
            except ValueError:
                continue
            out.append({"video_id": vid, "title": sn.get("title", ""),
                        "published": pub, "duration_s": None,
                        "channel": ch})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--max-new", type=int, default=5)
    ap.add_argument("--sources", default=None)
    args = ap.parse_args()

    root = Path(args.root)
    data_dir = root / "data"
    catalog_path = data_dir / "movies.json"
    seen_path = data_dir / "seen_ids.json"
    log_path = resolve_log_path(data_dir)
    sources_path = Path(args.sources) if args.sources else data_dir / "sources.json"

    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    movies = catalog["movies"]
    seen = json.loads(seen_path.read_text(encoding="utf-8"))
    sources = json.loads(sources_path.read_text(encoding="utf-8"))
    channels = sources["youtube_channels"]

    now = datetime.datetime.now(datetime.timezone.utc)
    since = now - datetime.timedelta(days=args.days)
    today = now.strftime("%Y-%m-%d")

    seen_yt = set(seen.get("youtube", []))
    skipped = seen.get("skipped", {})
    existing_slugs = {m["slug"] for m in movies}

    log_lines = [f"## {today} (UTC) — daily auto-update",
                 f"- Window: videos published since {since.date()} ({args.days} days).",
                 f"- Catalog before: {len(movies)} titles."]
    added, skipped_list, checked = [], [], []

    # ---- 1. YouTube RSS (no key needed) + optional Data API ----
    candidates = []  # {video_id, title, published, duration_s, channel}
    for ch in channels:
        status, body = fetch(YOUTUBE_RSS.format(cid=ch["channel_id"]))
        if status != 200 or not body:
            checked.append(f"{ch['name']}: RSS failed (HTTP {status}) — skipped, will retry tomorrow")
            continue
        entries = parse_rss(body)
        checked.append(f"{ch['name']}: RSS OK, {len(entries)} latest videos")
        for e in entries:
            e["channel"] = ch
            candidates.append(e)

    if os.environ.get("YOUTUBE_API_KEY"):
        api_cands = fetch_youtube_api(os.environ["YOUTUBE_API_KEY"], channels, since, checked)
        have = {c["video_id"] for c in candidates}
        candidates += [c for c in api_cands if c["video_id"] not in have]
        checked.append(f"YouTube Data API: {len(api_cands)} candidates")
    else:
        checked.append("YouTube Data API: no YOUTUBE_API_KEY secret — skipped (RSS used)")

    # ---- 2. Optional TMDB upcoming ----
    if os.environ.get("TMDB_API_KEY"):
        tmdb = fetch_tmdb_upcoming(os.environ["TMDB_API_KEY"], checked)
        have = {c["video_id"] for c in candidates}
        for t in tmdb:
            if t["video_id"] not in have:
                # Channel unknown from TMDB — verification below accepts only
                # if oEmbed says the author is a known official channel.
                candidates.append({"video_id": t["video_id"], "title": t["title"],
                                   "published": now, "duration_s": None,
                                   "channel": None, "year": t.get("year"),
                                   "from_tmdb": True})
        checked.append(f"TMDB: {len(tmdb)} upcoming trailers found")
    else:
        checked.append("TMDB: no TMDB_API_KEY secret — skipped (optional)")

    # ---- 3. Filter, verify, add (newest first, max --max-new) ----
    candidates.sort(key=lambda c: c["published"], reverse=True)
    for c in candidates:
        if len(added) >= args.max_new:
            break
        vid, title = c["video_id"], c["title"]
        if vid in seen_yt:
            continue  # already in the catalog — silent dedupe
        if vid in skipped and skipped[vid].get("until", "") >= today:
            continue  # skipped recently, do not re-check every day
        if c["published"] < since:
            continue
        if c.get("duration_s") is not None and c["duration_s"] < 15:
            skipped_list.append((title, vid, "too short (<15s) — likely a Short/clip"))
            continue
        ok, why = looks_like_trailer(title)
        if not ok:
            skipped_list.append((title, vid, why))
            continue
        ch = c.get("channel")
        if c.get("from_tmdb"):
            good, info, matched = verify_oembed_any_official(
                vid, [x["name"] for x in channels])
            if not good:
                skipped_list.append((title, vid, f"oEmbed verification failed: {info}"))
                continue
            ch = next(x for x in channels if x["name"] == matched)
        else:
            good, info = verify_oembed(vid, ch["name"])
            if not good:
                skipped_list.append((title, vid, f"oEmbed verification failed: {info}"))
                continue
        year = c.get("year") or c["published"].year
        clean = clean_title(title)
        slug = slugify(clean)
        n = 2
        base = slug
        while slug in existing_slugs:
            slug = f"{base}-{n}"
            n += 1
        movie = {"slug": slug, "title": clean, "year": int(year),
                 "category": ch["category"], "type": "trailer", "source": "youtube",
                 "video_id": vid, "genre": "Official Trailer", "cast": "",
                 "language": ch["language"], "where_to_watch": "Legal OTT / cinema",
                 "tagline": f"{clean} — official trailer, new on Zulker Movies.",
                 "added": today, "added_via": "auto-update"}
        added.append(movie)
        existing_slugs.add(slug)
        seen_yt.add(vid)

    # ---- 4. Internet Archive: candidates only, NEVER auto-added ----
    status, body = fetch(ARCHIVE_API, retries=2)
    if status == 200:
        try:
            docs = json.loads(body).get("response", {}).get("docs", [])
            have_arch = {m["video_id"] for m in movies if m["source"] == "archive"}
            new_docs = [d for d in docs if d.get("identifier") not in have_arch][:5]
            if new_docs:
                checked.append("Internet Archive: %d new candidate(s) logged for manual "
                               "public-domain check (NOT auto-added): %s" % (
                                   len(new_docs),
                                   ", ".join(f"{d.get('title')} ({d.get('identifier')})"
                                             for d in new_docs)))
            else:
                checked.append("Internet Archive: no new candidates")
        except json.JSONDecodeError:
            checked.append("Internet Archive: bad JSON — skipped")
    else:
        checked.append(f"Internet Archive: API failed (HTTP {status}) — skipped")

    # ---- 5. Write (unless dry run) ----
    log_lines.append("- Sources checked:")
    log_lines += [f"  - {c}" for c in checked]
    if added:
        log_lines.append(f"- ADDED ({len(added)}):")
        log_lines += [f"  - {m['title']} ({m['year']}, {m['category']}) — "
                      f"https://www.youtube.com/watch?v={m['video_id']}" for m in added]
    else:
        log_lines.append("- ADDED (0): no new verified trailers today.")
    if skipped_list:
        log_lines.append(f"- SKIPPED ({len(skipped_list)}):")
        log_lines += [f"  - {t} [{v}] — {r}" for t, v, r in skipped_list]
    log_lines.append(f"- Catalog after: {len(movies) + len(added)} titles.")
    log_lines.append("")

    if args.dry_run:
        print("\n".join(log_lines))
        print("DRY RUN — nothing was written.")
        return 0

    if added:
        movies[0:0] = added  # newest first, at the top of the catalog
        catalog["movies"] = movies
        catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
        seen["youtube"] = sorted(seen_yt)
    for t, v, r in skipped_list:
        skipped[v] = {"title": t, "reason": r, "until": (now + datetime.timedelta(days=7)).strftime("%Y-%m-%d")}
    seen["skipped"] = skipped
    seen_path.write_text(json.dumps(seen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with log_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    print(f"Done: +{len(added)} new trailer(s), {len(skipped_list)} skipped, "
          f"catalog now {len(movies)} titles.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
