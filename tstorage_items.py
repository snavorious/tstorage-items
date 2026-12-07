#!/usr/bin/env python3
"""tstorage_items.py - the seeder half of a two-stage ArchiveTeam project.

`tstorage-grab`'s `pipeline.py` is stage two: it consumes `file:<code>`
items a tracker hands it. This is stage one.

Discovery vector: tstorage.info's file codes are opaque, effectively-random
12-character strings (confirmed live: `245iwmsf5rms`, `e3jkcml22hyi`, ...) --
there is no sequential id space to sweep, unlike this project's bowlroll.net/
deviantart.com siblings. The real, complete discovery mechanism is the site's
own public catalogue: `/catalogue/?op=catalogue&per_page=30&page=N`, sorted
newest-upload-first by default (confirmed: its own "Latest uploaded files"
heading, and comparing two fetches minutes apart showed the same files in
the same order shifted by exactly the new uploads in between), with a
footer reporting the total ("(32068 total)" at the time this was written) --
walking page 1 through the last page is therefore a real, complete
enumeration of every file an uploader has chosen to make public. A file
NOT set to public is invisible to this project entirely; see tstorcore.py's
module docstring and FAQ at https://tstorage.info/pages/faq/.

Because the listing is live and newest-first, a full walk and a resumed
walk are different operations:

  --mode full          walk every page from 1 to the current last page --
                        the one-time (or very occasional) complete backfill.
  --mode incremental    (default once --state exists) walk forward from
                        page 1 only until the first ALREADY-SEEDED code is
                        seen (tracked in --state as `newest_seen_code`), then
                        stop -- everything after that point in a
                        newest-first listing was already captured by an
                        earlier run.

User profile pages (`user:<username>`, see tstorcore.archive_profile) are
NOT seeded by this tool: the catalogue listing does not expose an uploader's
username per row (only their filename/size/upload time/download count --
confirmed by inspecting the real listing HTML), so there is no way to
enumerate usernames without visiting each file's own page first, which is
the grab pipeline's job, not this lightweight seeder's. This is the same
"items discovered while crawling are not listed here" situation
ArchiveTeam's own `deviantart-items`/`urls-grab` wiki pages describe for
their own discovered-item cases -- a future enhancement could feed a newly-
seen uploader back to a real tracker via the same live backfeed mechanism
`warcutil.submit_backfeed` already implements for outlinks, if this project
is ever issued a real key for its own item queue; today it has none, so
this honestly isn't automated.

Multi-site: this tool originally only knew about tstorage.info. It now reads
`sites.json` (a registry shared in spirit with tstorage-grab's own
sites.json, though XFileSharing Pro's deployments vary enough in template
and feature availability that most sites running the same software do NOT
get a working catalogue walk for free -- see sites.json's per-site `notes`
for exactly what was checked and why each non-tstorage.info site currently
has `catalogue_verified: false`). `--site` selects a registry entry;
omitting it keeps the original tstorage.info behavior, including the
historical bare `file:<code>` output format (no domain prefix), so existing
state files and tracker queues are unaffected. Any other `--site` emits the
grab pipeline's `<domain>|file:<code>` item-name format instead.

Examples:
  python3 tstorage_items.py --survey
  python3 tstorage_items.py --mode full --out items.txt --state state.json
  python3 tstorage_items.py --out items.txt --state state.json --limit 5000
  python3 tstorage_items.py --site katfile.com --survey
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
DEFAULT_SITE = "tstorage.info"
TOTAL_RE = re.compile(r'\((\d+)\s+total\)')
LAST_PAGE_RE = re.compile(r"page=(\d+)'>Next")


def _load_site_registry():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sites.json")
    with open(path, encoding="utf-8") as fh:
        return {k: v for k, v in json.load(fh).items() if not k.startswith("_")}


SITE_REGISTRY = _load_site_registry()


def code_re_for(domain):
    return re.compile(r'<div class="link"><a href="https://' + re.escape(domain) +
                       r'/([a-zA-Z0-9]{8,16})"')


BASE = "https://" + DEFAULT_SITE
CODE_RE = code_re_for(DEFAULT_SITE)


def _ssl_context():
    """See tstorcore.py's module docstring: tstorage.info's server sends
    only its leaf certificate, never the GlobalSign intermediate that
    issued it. Same fix, independently re-applied here since this seeder
    is meant to run standalone, without importing the grab pipeline."""
    import ssl
    ctx = ssl.create_default_context()
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        grab_core = os.path.join(here, os.pardir, "grab", "tstorcore.py")
        if os.path.exists(grab_core):
            src = open(grab_core, encoding="utf-8").read()
            m = re.search(
                r'_TSTORAGE_MISSING_INTERMEDIATE = """(.*?)"""', src, re.S)
            if m:
                ctx.load_verify_locations(cadata=m.group(1))
    except Exception:
        pass
    return ctx


_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_ssl_context()))


def fetch_catalogue_page(page, per_page=30, retries=4, log=print, base=None):
    base = base or BASE
    url = "%s/catalogue/?op=catalogue&per_page=%d&page=%d" % (base, per_page, page)
    last_exc = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with _OPENER.open(req, timeout=30) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:
            last_exc = exc
            log("retrying page %d after %s" % (page, exc))
            time.sleep(3.0 * (attempt + 1))
    raise last_exc


def parse_catalogue_page(html_text, code_re=None):
    """Returns (codes_in_display_order, total_files, last_page)."""
    codes = (code_re or CODE_RE).findall(html_text)
    m = TOTAL_RE.search(html_text)
    total = int(m.group(1)) if m else None
    m = LAST_PAGE_RE.search(html_text)
    # the "Next >>" link's own page number IS the next page, not the last
    # one; the last page number is the highest page=N link anywhere on the
    # page, found separately since "..." collapses the middle of the range
    last_pages = [int(p) for p in re.findall(r"page=(\d+)'>\d+</a>", html_text)]
    last_page = max(last_pages) if last_pages else None
    return codes, total, last_page


def load_state(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {"newest_seen_code": None}


def save_state(path, state):
    if not path:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, path)


def walk_catalogue(mode, state, limit, delay, log=print, base=None, code_re=None):
    """Yields file codes in newest-first display order. `mode` "full" walks
    every page through the detected last page; "incremental" stops at the
    first code already recorded in `state["newest_seen_code"]`."""
    page = 1
    seen_total = None
    last_page = None
    newest_this_run = None
    emitted = 0
    target = state.get("newest_seen_code") if mode == "incremental" else None

    while True:
        html_text = fetch_catalogue_page(page, log=log, base=base)
        codes, total, lp = parse_catalogue_page(html_text, code_re=code_re)
        if seen_total is None:
            seen_total = total
        if last_page is None:
            last_page = lp
        if not codes:
            log("page %d: no codes found; stopping" % page)
            break
        if newest_this_run is None:
            newest_this_run = codes[0]
        for code in codes:
            if target and code == target:
                log("reached previously-seeded code %r on page %d; "
                    "incremental walk complete" % (target, page))
                state["newest_seen_code"] = newest_this_run
                return
            yield code
            emitted += 1
            if limit and emitted >= limit:
                log("hit --limit %d mid-walk; resume point not advanced "
                    "past what was actually emitted" % limit)
                # Only safe to advance newest_seen_code when the FULL set of
                # codes newer than the previous mark has been emitted --
                # stopping early mid-page means the next run must re-walk
                # from the top to avoid silently skipping anything between
                # here and the old mark.
                return
        if mode == "full" and last_page and page >= last_page:
            log("reached last page (%d of %d total file(s))" % (page, seen_total or -1))
            break
        page += 1
        if delay:
            time.sleep(delay)

    if newest_this_run:
        state["newest_seen_code"] = newest_this_run


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["full", "incremental"], default=None,
                    help="default: incremental if --state already has a "
                    "newest_seen_code, else full")
    ap.add_argument("--out", help="append file:<code> lines here")
    ap.add_argument("--state", help="JSON file tracking the newest code "
                    "seen, so a re-run only emits what's new")
    ap.add_argument("--limit", type=int, default=0,
                    help="stop after this many codes (0 = no limit, "
                    "walk to completion)")
    ap.add_argument("--delay", type=float, default=1.0,
                    help="seconds between catalogue page fetches "
                    "(default: 1.0 -- see README for why this is "
                    "self-imposed, not site-mandated)")
    ap.add_argument("--survey", action="store_true",
                    help="report the catalogue's current size, write nothing")
    ap.add_argument("--site", default=DEFAULT_SITE,
                    help="domain to walk, from sites.json (default: %s). "
                    "Must have catalogue_verified: true there -- most "
                    "XFileSharing Pro sites do NOT, even though they run "
                    "the same software; see sites.json's notes for why "
                    "each one currently fails." % DEFAULT_SITE)
    ap.add_argument("--list-sites", action="store_true",
                    help="print every registered site and its "
                    "catalogue_verified status, write nothing")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    log = (lambda *a: None) if args.quiet else (lambda m: print(m, file=sys.stderr))

    if args.list_sites:
        for domain, info in sorted(SITE_REGISTRY.items()):
            print("%-20s catalogue_verified=%-5s %s" % (
                domain, info.get("catalogue_verified", False), info.get("notes", "")))
        return 0

    site = SITE_REGISTRY.get(args.site)
    if not site:
        log("unknown site %r -- not in sites.json; see --list-sites" % args.site)
        return 1
    if not site.get("catalogue_verified"):
        log("site %r has no verified working catalogue (see sites.json: %s) "
            "-- refusing to walk it" % (args.site, site.get("notes", "")))
        return 1
    base = "https://" + args.site
    code_re = code_re_for(args.site)
    item_prefix = "" if args.site == DEFAULT_SITE else (args.site + "|")

    state = load_state(args.state)
    mode = args.mode or ("incremental" if state.get("newest_seen_code") else "full")

    if args.survey:
        html_text = fetch_catalogue_page(1, log=log, base=base)
        _, total, last_page = parse_catalogue_page(html_text, code_re=code_re)
        print("catalogue: %s file(s) across %s page(s); resume state: %s"
              % (total, last_page, state.get("newest_seen_code") or "(none, would do a full walk)"))
        return 0

    codes = []
    for code in walk_catalogue(mode, state, args.limit, args.delay, log=log,
                               base=base, code_re=code_re):
        codes.append(code)

    if not codes:
        log("nothing new to seed")
        save_state(args.state, state)
        return 0

    if args.out:
        with open(args.out, "a", encoding="utf-8") as fh:
            for c in codes:
                fh.write("%sfile:%s\n" % (item_prefix, c))
    else:
        for c in codes:
            print("%sfile:%s" % (item_prefix, c))

    save_state(args.state, state)
    log("seeded %d file code(s) (mode=%s, site=%s)" % (len(codes), mode, args.site))
    return 0


if __name__ == "__main__":
    sys.exit(main())
