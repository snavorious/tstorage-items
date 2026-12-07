# tstorage-items

The seeder half of a two-stage ArchiveTeam-style project, originally for
[tstorage.info](https://tstorage.info/) and now also covering katfile.com.
[`tstorage-grab`](https://github.com/snavorious/tstorage-grab)'s
`pipeline.py` is stage two: it consumes `file:<code>` items a tracker hands
it. This is stage one, which the project would otherwise be missing -- a
warrior draining whatever the tracker holds would stop as soon as it ran
dry, with nothing to refill the queue.

## Multi-site support -- two sites work, three don't (yet)

`tstorage-grab`'s own `sites.json` lists several other sites confirmed to
run the same XFileSharing Pro software as tstorage.info. **Running the same
software turned out not to mean a working bulk-discovery method comes for
free** -- each one needed checking on its own terms:

* **katfile.com -- works.** It has no `/catalogue/` page, but a real,
  complete, actively-maintained XML sitemap instead: 637 parts at
  verification time (`sitemap_01.xml` .. `sitemap_637.xml`), the oldest
  files dated 2016, the newest part last-modified the same day as
  verification. Sampling 14 parts across the full range estimates **~6.37
  million files** -- about 200x tstorage.info's corpus. `--site katfile.com`
  walks it (`discovery.method: "xml_sitemap"` in `sites.json`, handled by
  `walk_sitemap`/`fetch_sitemap_part`, distinct from tstorage.info's
  `walk_catalogue`/`fetch_catalogue_page` since a sitemap's parts seal once
  full instead of being one live newest-first listing).
  **Important asterisk**: `tstorage-grab` fetches the resulting file pages
  fine and now genuinely attempts the download step too (katfile.com has no
  separate `/download` page -- the grab pipeline detects and replicates its
  self-posting form instead), but that attempt hits a live Cloudflare
  Turnstile challenge every time -- confirmed directly (see `tstorage-grab`'s
  README). This project does not attempt to solve it, so katfile.com items
  seed correctly and their metadata archives correctly, but no real
  downloaded file bytes come back without a human solving that challenge by
  hand.
* **filejoker.net, hotlink.cc, novafile.org -- no working method found.**
  filejoker.net's `/catalogue/` returns 200 but zero real file links; no
  sitemap exists either. novafile.org's homepage has no catalogue/browse
  link in it at all and `/catalogue/` 404s. hotlink.cc's `/catalogue/` does
  return real listings, but the content was byte-identical across page
  numbers 1, 2, 50, 100, 500, 1000, 5000, and 10000 (and a re-fetch of page
  1 three seconds later) -- its pagination doesn't appear to respond to
  that parameter on this install. hotlink.cc also turned out to paywall its
  real content (a sampled file required a Premium account; only a
  degraded preview was free), which this project won't try to work around
  regardless of discovery. `sites.json` records the specifics per site.

`--site <domain>` selects a registry entry; `tstorage_items.py` refuses to
walk anything whose `discovery.verified` isn't `true` rather than silently
emitting nothing or garbage:

```
python3 tstorage_items.py --list-sites
python3 tstorage_items.py --site tstorage.info --survey    # works (default)
python3 tstorage_items.py --site katfile.com --survey      # works
python3 tstorage_items.py --site filejoker.net --survey    # refuses, explains why
python3 tstorage_items.py --site katfile.com --mode full --out kf.txt --state kf_state.json
```

Output for the default site stays the historical bare `file:<code>` format
(no behavior change for anything already relying on it); any other site
emits `tstorage-grab`'s `<domain>|file:<code>` item-name format.

## Discovery vector

tstorage.info's file codes are opaque, effectively-random 12-character
strings (confirmed live: `245iwmsf5rms`, `e3jkcml22hyi`, ...) -- there is no
sequential id space to sweep, unlike this project's bowlroll.net/
deviantart.com siblings. The real, complete discovery mechanism is the
site's own public catalogue, `/catalogue/?op=catalogue&per_page=30&page=N`,
sorted newest-upload-first by default (confirmed: its own "Latest uploaded
files" heading, and the same ordering holding across repeated fetches
minutes apart, shifted only by the new uploads in between), with a footer
reporting the total -- "(32068 total)" across 1069 pages at the time this
was written.

Because the listing is live and newest-first, two walk modes exist:

* `--mode full` -- walk every page from 1 to the current last page. The
  one-time (or very occasional) complete backfill.
* `--mode incremental` (default once `--state` already has a resume point)
  -- walk forward from page 1 only until the first already-seeded code is
  seen, then stop. Everything after that point in a newest-first listing
  was already captured by an earlier run.

```
python3 tstorage_items.py --survey
python3 tstorage_items.py --mode full --out items.txt --state state.json
python3 tstorage_items.py --out items.txt --state state.json --limit 5000
```

`--state` tracks the newest code seen, so a re-run only emits what's
genuinely new; hitting `--limit` mid-walk deliberately does NOT advance
that mark (see `tstorage_items.py`'s own comments) -- stopping early must
never cause the next run to silently skip whatever was between the old
mark and wherever this run happened to stop.

**User profile pages (`user:<username>`) are not seeded by this tool.** The
catalogue listing does not expose an uploader's username per row (only
filename/size/upload-time/download-count -- confirmed by inspecting the
real listing HTML), so there is no way to enumerate usernames without
visiting each file's own page first, which is the grab pipeline's job, not
this lightweight seeder's. See `tstorage-grab`'s README/SUBMISSION.md for
what a future fix would need.

**What this is not**: a guarantee every catalogue entry is still
downloadable by the time a warrior gets to it (an uploader can always
delete a file after it was seeded, same as any other seeder's output going
briefly stale) -- the grab pipeline discovers and records that outcome, not
a failure of this seeder.

## Tests

```
python3 tests/test_items.py
```

Fully offline -- mocks every HTTP call.

## License

MIT.
