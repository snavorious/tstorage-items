#!/usr/bin/env python3
"""Unit tests for tstorage_items.py (no network needed)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
import tstorage_items as TI


def _fake_page(codes, total=32068, last_page=1069):
    rows = "".join(
        '<div class="link"><a href="https://tstorage.info/%s">x</a></div>' % c
        for c in codes)
    return (rows + "<div class=\"paging\">"
           + "".join("<a href='?page=%d'>%d</a>" % (n, n) for n in range(1, 8))
           + "<a href='?page=2'>Next &#187;</a><br>"
           + "<small>(%d total)</small></div>" % total)


def test_parse_catalogue_page():
    html = _fake_page(["aaaaaaaaaaaa", "bbbbbbbbbbbb"])
    codes, total, last_page = TI.parse_catalogue_page(html)
    assert codes == ["aaaaaaaaaaaa", "bbbbbbbbbbbb"]
    assert total == 32068
    assert last_page == 7
    print("test_items: parse_catalogue_page reads codes/total/last-page "
          "off the real catalogue markup shape")


def test_walk_full_mode():
    pages = {
        1: _fake_page(["cccccccccc01", "cccccccccc02"]),
        2: _fake_page(["cccccccccc03", "cccccccccc04"]),
        3: _fake_page(["cccccccccc05"]),
    }
    real = TI.fetch_catalogue_page
    TI.fetch_catalogue_page = lambda page, **kw: pages.get(page, "")

    def fake_parse(html_text, code_re=None):
        codes, total, _ = real_parse(html_text, code_re=code_re)
        return codes, total, 3   # pretend the catalogue is exactly 3 pages
    real_parse = TI.parse_catalogue_page
    TI.parse_catalogue_page = fake_parse
    try:
        state = {"newest_seen_code": None}
        codes = list(TI.walk_catalogue("full", state, limit=0, delay=0,
                                       log=lambda *_: None))
    finally:
        TI.fetch_catalogue_page = real
        TI.parse_catalogue_page = real_parse
    assert codes == ["cccccccccc01", "cccccccccc02", "cccccccccc03", "cccccccccc04", "cccccccccc05"]
    assert state["newest_seen_code"] == "cccccccccc01"
    print("test_items: a full walk visits every page and records the "
          "newest code seen")


def test_walk_incremental_stops_at_known_code():
    pages = {
        1: _fake_page(["newnewnew001", "newnewnew002"]),
        2: _fake_page(["oldoldold001", "oldoldold002"]),   # oldoldold001 is the previous mark
    }
    real = TI.fetch_catalogue_page
    TI.fetch_catalogue_page = lambda page, **kw: pages.get(page, "")
    try:
        state = {"newest_seen_code": "oldoldold001"}
        codes = list(TI.walk_catalogue("incremental", state, limit=0, delay=0,
                                       log=lambda *_: None))
    finally:
        TI.fetch_catalogue_page = real
    assert codes == ["newnewnew001", "newnewnew002"]
    assert state["newest_seen_code"] == "newnewnew001"
    print("test_items: an incremental walk stops at the previously-seeded "
          "code and only emits what's genuinely new")


def test_walk_respects_limit_without_advancing_state_early():
    pages = {1: _fake_page(["cccccccccc01", "cccccccccc02", "cccccccccc03"])}
    real = TI.fetch_catalogue_page
    TI.fetch_catalogue_page = lambda page, **kw: pages.get(page, "")
    try:
        state = {"newest_seen_code": None}
        codes = list(TI.walk_catalogue("full", state, limit=2, delay=0,
                                       log=lambda *_: None))
    finally:
        TI.fetch_catalogue_page = real
    assert codes == ["cccccccccc01", "cccccccccc02"]
    # Stopping mid-page on a limit must NOT advance the resume mark -- doing
    # so would make the next incremental run silently skip cccccccccc03.
    assert state["newest_seen_code"] is None
    print("test_items: hitting --limit mid-walk does not advance the "
          "resume mark, so nothing gets silently skipped next run")


def test_state_roundtrip():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "state.json")
    state = TI.load_state(path)
    assert state == {"newest_seen_code": None}
    state["newest_seen_code"] = "abc123"
    TI.save_state(path, state)
    reloaded = TI.load_state(path)
    assert reloaded == {"newest_seen_code": "abc123"}
    print("test_items: state save/load round-trips")


def test_site_registry_default_is_tstorage():
    assert TI.SITE_REGISTRY["tstorage.info"]["catalogue_verified"] is True
    assert TI.SITE_REGISTRY["katfile.com"]["catalogue_verified"] is False
    print("test_items: sites.json marks tstorage.info verified and "
          "katfile.com (no working catalogue found) unverified")


def test_code_re_for_is_domain_specific():
    html = _fake_page_for_domain("katfile.com", ["ffffffffffff"])
    assert TI.code_re_for("katfile.com").findall(html) == ["ffffffffffff"]
    assert TI.code_re_for("tstorage.info").findall(html) == []
    print("test_items: code_re_for() only matches links for its own domain")


def _fake_page_for_domain(domain, codes, total=1, last_page=1):
    rows = "".join(
        '<div class="link"><a href="https://%s/%s">x</a></div>' % (domain, c)
        for c in codes)
    return rows + "<small>(%d total)</small>" % total


def test_rejects_unverified_and_unknown_site_in_main():
    rc = TI.main(["--site", "katfile.com", "--survey", "--quiet"])
    assert rc == 1
    rc = TI.main(["--site", "not-a-real-site.example", "--survey", "--quiet"])
    assert rc == 1
    print("test_items: main() refuses to walk an unverified or unknown site")


def main():
    test_parse_catalogue_page()
    test_walk_full_mode()
    test_walk_incremental_stops_at_known_code()
    test_walk_respects_limit_without_advancing_state_early()
    test_state_roundtrip()
    test_site_registry_default_is_tstorage()
    test_code_re_for_is_domain_specific()
    test_rejects_unverified_and_unknown_site_in_main()
    print("test_items: all passed")


if __name__ == "__main__":
    main()
