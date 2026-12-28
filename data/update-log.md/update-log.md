# Zulker Movies — daily auto-update log

One entry per run, newest at the bottom. Each entry lists the sources
checked, titles added, and titles skipped with the reason.

## 2026-12-28 (UTC) — setup + dry-run verification (manual, local)

- System built. Catalog extracted from zulker-movies-v2.html: 48 titles
  (33 trailers, 15 full movies). Template + build script verified locally:
  generated index.html has 48 titles, 0 static iframes, 0 Google Fonts,
  inline JS passes node --check, OG description kept as in v2.
- Dry run of scripts/update_catalog.py --dry-run (writes nothing, took ~3 min
  because 5 feeds returned HTTP 503 and were retried; retry count since
  reduced to 2 with a 15s timeout):
  - RSS parsed OK: Marvel Entertainment (15 videos), Netflix (15 videos).
    T-Series, YRF, Warner Bros., Universal, Disney Animation feeds failed
    with HTTP 503 from this machine — logged as "skipped, will retry
    tomorrow". No feed failure breaks the run.
  - Would ADD (2, both oEmbed-verified as official Netflix trailers):
    Bridgerton: Season 5 (ovCGEfTqDdo), 3 Body Problem: Season 2 (_7NcHgMewJk).
    Both re-checked independently via oEmbed (author: Netflix).
  - SKIPPED (23) with reasons: clips, NFL Christmas posts, holiday posts,
    "Now Playing" promos — title filter works. Existing titles were not
    re-added (all 31 YouTube IDs are in data/seen_ids.json).
  - Internet Archive: 5 new candidates logged for manual public-domain check
    (NOT auto-added): Marido De Ocasion (1952), Sacachispas (1950),
    La Mentirosa (1942), En El Viejo Buenos Aires (1942), En La Tierra Del
    Guaran (1934).
  - No TMDB / YouTube Data API key set — both sources skipped silently, as designed.
- No titles added in the dry run (dry-run mode writes nothing). First real
  run will be the GitHub Actions schedule after deploy.

## 2026-12-28 (UTC) — manual legal-expansion run (local, NOT deployed)

- Sources checked: Internet Archive advancedsearch (feature_films 1920-1965,
  top downloads) + metadata API per title; Dailymotion API (warnerbrospictures,
  studiocanal, justwatch, teasertrailer channels) + oEmbed per video;
  Bilibili web search API + embed research.
- ADDED (9) — catalog 48 -> 57 titles (36 trailers, 21 full movies):
  Archive.org full movies, all mediatype=movies with
  license=http://creativecommons.org/licenses/publicdomain/ and a playable
  .mp4 file confirmed via the metadata API, embed URL HEAD 200:
  - The Phantom of the Opera (1925, ThePhantomoftheOpera, 106 min)
  - The Lost World (1925, lost_world)
  - Battleship Potemkin (1925, BattleshipPotemkin, 73 min)
  - Carnival of Souls (1962, CarnivalofSouls, 82 min)
  - Scarlet Street (1945, ScarletStreet, 103 min)
  - D.O.A. (1949, doa_1949, 83 min)
  Dailymotion official trailers, all oEmbed-verified author STUDIOCANAL:
  - Ink (2026, xbvffji) — Danny Boyle, Jack O'Connell / Guy Pearce / Claire Foy
  - Shaun the Sheep: The Beast of Mossy Bottom (2026, xb0wtqy)
  - Pressure (2026, xawh2ja) — Andrew Scott / Brendan Fraser
- REJECTED:
  - The Fast and the Furious (1954, archive) — metadata has NO licenseurl,
    so public-domain status could not be confirmed from the source; skipped.
  - Archive identifiers "Suddenly" and "Dressed_To_Kill" — metadata API
    returned empty/no such item; the correct "dressed_to_kill" (1946 Sherlock
    Holmes) exists but was not added (kept additions to 9; it is a verified
    candidate for a later run).
  - Dailymotion search-API results — mostly re-uploads, short-drama app
    compilations and fan/AI content (e.g. Harry Potter AU anime, "FULL MOVIE"
    short dramas from Aster Mount / Primrose Glade / ReplicationWatch
    channels); none added. Only the verified STUDIOCANAL channel uploads
    were used.
  - Bilibili — 0 added. Embed format exists
    (player.bilibili.com/player.html?bvid=...), but the only full movies
    found are user uploads from random accounts (e.g. Nosferatu 1922 upload
    by user "失落皇后", Nosferatu 2024 by "丛台王子"), not official/licensed
    uploads; Bilibili's licensed films are region-locked to mainland China
    and often paywalled/login-gated, 1080p+ needs a logged-in account, and
    the site template has no bilibili source/embed support. No bvid was
    guessed or added.
- Verification: build_site.py rebuilt index.html (57 titles, 51,153 bytes,
  0 static iframes, 0 Google Fonts, JS syntax OK); all 9 new IDs present in
  the generated HTML; all 6 Archive embed URLs HEAD 200; all 3 Dailymotion
  oEmbed calls 200 with author STUDIOCANAL. No headless browser is installed
  on this machine, so a 390px live render could not be run here — no CSS or
  layout was changed (catalog data only), and the same template previously
  measured 0px overflow at 390px.
- NOT deployed — files are local only; parent to deploy via Brave.
