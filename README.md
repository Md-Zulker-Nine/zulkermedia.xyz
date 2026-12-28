# Zulker Movies — Daily Auto-Update System ($0)

Every day at **09:00 Asia/Kuala_Lumpur**, GitHub Actions checks the official
studio YouTube channels, finds new trailers from the last 7 days, verifies
each one, and adds up to 5 to the site. The site then re-deploys itself via
Cloudflare Pages. **Nobody has to ask for it, and nobody has to press a
button.** The daily log (`data/update-log.md`) shows what was added and what
was skipped, every day.

## What runs daily (automatic, no key needed)

1. `scripts/update_catalog.py` reads the official channels in
   `data/sources.json` (Marvel, T-Series, YRF, Netflix, Warner Bros.,
   Universal, Disney Animation) through their free public YouTube RSS feeds.
2. It keeps only videos from the last 7 days with "trailer / teaser / first
   look / sneak peek" in the title. Behind-the-scenes, interviews, clips,
   Shorts, fan trailers and "full movie" videos are excluded.
3. Every candidate is verified with YouTube oEmbed: the video must exist
   **and** the author must be the expected official channel. Anything
   unverified is skipped and logged — never added.
4. At most 5 new trailers a day, newest first. Existing titles are never
   deleted. A `data/seen_ids.json` list stops the same video being added twice.
5. `scripts/build_site.py` rebuilds `index.html` from `data/movies.json` +
   `template.html`, keeping the same mobile-first, fast design (0 static
   iframes, no Google Fonts).
6. If anything changed, the workflow commits to `main` and Cloudflare Pages
   deploys it automatically.

## What is NOT automatic (by design — legal safety)

- **Full movies from the Internet Archive are never auto-added.** The
  updater only lists up to 5 new archive candidates in the daily log.
  A human must confirm each one is really public domain / Creative
  Commons, then add it to `data/movies.json` by hand. This is deliberate.
- The updater cannot know a film's cast, genre or OTT home, so new trailers
  get `genre: "Official Trailer"`, empty cast, and "Legal OTT / cinema".
  Edit `data/movies.json` any time to fill those in — the next build keeps
  your edits (the updater only *appends* new rows).

## Files (copy this whole folder to the repo root to deploy)

| File | What it is |
|---|---|
| `index.html` | Generated site (built from template + catalog). Do not edit by hand. |
| `template.html` | The v2 site design with `__CATALOG_JS__`, `__TRAILER_COUNT__`, `__FULL_COUNT__`, `__OG_DESCRIPTION__` placeholders. Edit design here. |
| `data/movies.json` | The catalog: 48 titles to start (33 trailers + 15 full movies). |
| `data/seen_ids.json` | Dedupe list: every video ID already on the site + recently skipped ones. |
| `data/sources.json` | Machine-readable source list (what the updater reads). |
| `data/sources.md` | Human-readable source list, with how each channel was verified. |
| `data/update-log.md` | Daily log: sources checked, titles added, titles skipped + why. |
| `scripts/update_catalog.py` | The daily updater (Python stdlib only). |
| `scripts/build_site.py` | Rebuilds `index.html` from the catalog + template, with checks. |
| `.github/workflows/daily-update.yml` | The daily schedule (01:00 UTC = 09:00 KL) + manual run button. |

## Optional: add a free API key later (not required)

The updater works fully on RSS with no key. Two optional keys make it more
reliable / wider:

1. **TMDB** (upcoming movies): free key at themoviedb.org → Settings → API.
   A TMDB title is added only if its YouTube trailer's author is a known
   official channel.
2. **YouTube Data API**: free quota 10,000 units/day in Google Cloud Console.
   Used instead of RSS when YouTube rate-limits the feeds.

How to add (GitHub web UI, 2 minutes):
repo → **Settings → Secrets and variables → Actions → New repository secret**
→ name `TMDB_API_KEY` (or `YOUTUBE_API_KEY`), value = the key → Add secret.
**Never put a key in any file or commit it.** If a secret is absent, that
source is skipped silently.

## How to add / remove a source channel

1. Confirm it is the *official* studio channel (verified tick / studio name).
2. Add one entry to `data/sources.json` and one row to `data/sources.md`.
3. Commit both files. The next daily run picks it up.
4. To remove one, delete its entries from both files. Titles already added
   stay on the site.

## How to turn the daily run off

- GitHub repo → **Actions** tab → **Daily auto-update** (left sidebar) →
  **⋯ → Disable workflow**. Re-enable the same way. The live site is not
  affected — it just stops getting new trailers.
- Or delete `.github/workflows/daily-update.yml` from the repo.

## How to restore the site if a bad auto-update ever ships

1. GitHub repo → **Commits** → find the bad `Auto-update: <date> …` commit
   → **Revert** (or `git revert <commit>`). That restores the previous
   catalog and `index.html`.
2. Cloudflare Pages redeploys automatically from `main` — no Pages setting
   changes needed. The Pages source branch stays `main`.
3. To stop it happening again for one video, add its video ID to
   `data/seen_ids.json` under `skipped` (with a `reason` and an `until` date),
   or remove that channel from `data/sources.json`.

## Run it yourself (before deploying, or any time)

```bash
# dry run — prints what would happen, writes nothing
python3 scripts/update_catalog.py --dry-run

# real local run + rebuild
python3 scripts/update_catalog.py
python3 scripts/build_site.py
```

Requires Python 3.10+ and (for the JS check) Node.js. No pip packages:
both scripts use the Python standard library only.
