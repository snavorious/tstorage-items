# tstorage-items

The seeder half of a two-stage ArchiveTeam-style project, originally for
[tstorage.info](https://tstorage.info/) and now covering every
`catalogue_verified: true` site in `sites.json`.
[`tstorage-grab`](https://github.com/snavorious/tstorage-grab)'s
`pipeline.py` is stage two: it consumes `file:<code>` items a tracker hands
it. This is stage one, which the project would otherwise be missing -- a
warrior draining whatever the tracker holds would stop as soon as it ran
dry, with nothing to refill the queue.

## Multi-site support -- and its real limits

`tstorage-grab`'s own `sites.json` lists several other sites confirmed to
run the same XFileSharing Pro software as tstorage.info (katfile.com,
filejoker.net, hotlink.cc, hydracker.com, novafile.org, and others).
**Running the same software turned out not to mean a working catalogue
walk comes for free.** Checking each one live on 2026-12-07: katfile.com
and novafile.org simply don't expose a `/catalogue/` page (404); hotlink.cc
and filejoker.net have one, but it's a different template with none of
tstorage.info's markup; hydracker.com's redirects away (likely login-gated).
`sites.json` in this repo records exactly what was checked and why, per
site, and only `tstorage.info` is currently `catalogue_verified: true`.
`--site <domain>` selects a registry entry; `tstorage_items.py` refuses to
walk anything not marked verified rather than silently emitting nothing or
garbage. Making another site's catalogue (or a different discovery method
for sites with no catalogue at all) actually work is real, site-specific
reverse-engineering work this change doesn't attempt -- it only builds the
framework and is honest about what's left:

```
python3 tstorage_items.py --list-sites
python3 tstorage_items.py --site tstorage.info --survey   # works (default)
python3 tstorage_items.py --site katfile.com --survey     # refuses, explains why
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
