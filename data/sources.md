# Sources — where the daily auto-update looks

Every source below is free and needs **no API key**, except the two optional
ones at the bottom. Only official studio channels are used — never fan
channels, re-uploads, or "full movie" channels. The machine-readable copy
of this list is `data/sources.json` (the updater reads that file).

## YouTube official channels (RSS feeds, no key needed)

YouTube publishes a free RSS feed for every channel:
`https://www.youtube.com/feeds/videos.xml?channel_id=<CHANNEL_ID>`

| Channel | Handle | Channel ID | What it provides | Verified |
|---|---|---|---|---|
| Marvel Entertainment | @marvel | UCvC4D8onUfXzvjTOM-dBfEA | Marvel trailers/teasers | oEmbed author "Marvel Entertainment" on Avengers: Doomsday trailer, 28 Dec 2026 |
| T-Series | @tseries | UCq-Fj5jknLsUf-MWSy4_brA | Bollywood trailers, songs-teasers | Long-established official ID; author re-checked by oEmbed on every video added |
| YRF (Yash Raj Films) | @yrf | UCbCmjCuTUZos6Inko4u57UQ | Bollywood trailers | Long-established official ID; author re-checked by oEmbed on every video added |
| Netflix | @Netflix | UCWOA1ZGywLbqmigxE4Qlvuw | Netflix series/film trailers | RSS fetched 28 Dec 2026, feed title "Netflix" |
| Warner Bros. | @WarnerBrosPictures | UCjmJDM5pRKbUlVIzDYYWb6g | Hollywood trailers | RSS fetched 28 Dec 2026, feed title "Warner Bros." (entries incl. "Evil Dead Burn \| Official Trailer") |
| Universal Pictures | @UniversalPictures | UCq0OueAsdxH6b8nyAspwViw | Hollywood trailers | Long-established official ID; author re-checked by oEmbed on every video added |
| Walt Disney Animation Studios | @disneyanimation | UC_976xMxPgzIa290Hqtk-9g | Animation trailers | ID confirmed by several public listings 28 Dec 2026 (Inoreader RSS analytics, Yandex, vidIQ); author re-checked by oEmbed on every video added |

Notes:
- YouTube sometimes returns HTTP 503 for RSS from a datacentre IP. The
  updater retries each feed 3 times and treats a failed feed as "skipped
  today, retry tomorrow" — a failed feed never breaks the site or the run.
- Only videos published in the last 7 days, with "trailer / teaser / first
  look / sneak peek" in the title, are considered. Behind-the-scenes,
  interviews, clips, Shorts, fan trailers and "full movie" videos are
  excluded by title. Every candidate is then verified with YouTube oEmbed
  (the video must exist and the author must be the expected official
  channel) before it is added. Unverified = skipped + logged.

## Internet Archive (public-domain full movies — candidates only, never auto-added)

- API: `https://archive.org/advancedsearch.php?q=collection:feature_films+AND+year:[1920 TO 1965]&…&sort[]=addeddate+desc&output=json`
- What it provides: newly added old feature films that *may* be public domain.
- Rule: the updater only **lists** up to 5 new candidates in the daily log.
  A human must confirm each title is really public domain / Creative
  Commons before it is added to `data/movies.json` by hand. This is
  deliberate — archive.org hosts some films whose rights are unclear, and
  auto-adding one could put a non-free film on the site.

## Optional sources (need a free key, only if you want them later)

| Source | Secret name | What it adds |
|---|---|---|
| TMDB (The Movie Database) | `TMDB_API_KEY` | Upcoming movies list; a title is added only if its YouTube trailer's oEmbed author is one of the official channels above. Free key: themoviedb.org → Settings → API. |
| YouTube Data API | `YOUTUBE_API_KEY` | Same channels as RSS, but via the official API — more reliable when YouTube rate-limits RSS feeds. Free quota: 10,000 units/day (a daily run uses ~100). |

If a secret is not set, that source is skipped silently and the run still
works on RSS alone. **Never put a key in any file — only in GitHub
Secrets (repo → Settings → Secrets and variables → Actions).**

## Adding or removing a channel

1. Find the channel's ID: open the channel page, or use its RSS feed URL.
   Confirm it is the *official* studio channel (verified tick / studio name).
2. Add one entry to `data/sources.json` (name, handle, channel_id, category,
   language) and one row to this file.
3. Commit both files. The next daily run will pick the new channel up.
4. To remove a channel, delete its entry from both files. Already-added
   titles stay on the site — the updater never deletes titles.
