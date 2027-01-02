"""Tests for lh_whatson.py and the shells make_shells.py writes. Fixtures: the scraper's first real output, 4 Dec 2026.

    python3 -m pytest -q test_lh_whatson.py
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lh_whatson  # noqa: E402

base = lh_whatson.base
FX = HERE / "fixtures"
TODAY = "2026-12-04"


def scrape(area):
    return json.loads((FX / f"{area}-events.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("area", ["leeds", "harrogate"])
def test_ingest_check_and_towns(area):
    lh_whatson.configure(area)
    state, note = base.ingest(scrape(area), None, TODAY)
    events = state["DATA"]["events"]
    assert events and "previous scraped events survive" in note
    errors, warnings = base.validate(state["DATA"])
    assert errors == []
    # The Duck & Drake's site has no https; its plain http links are a warning, never anything else.
    assert all("plain http link http://duckndrake.co.uk/" in w for w in warnings), warnings[:3]
    towns = set(lh_whatson.AREAS[area]["TOWNS"]) | {lh_whatson.AREAS[area]["FALLBACK_TOWN"]}
    assert {e["town"] for e in events} <= towns
    assert {s["name"] for s in state["DATA"]["meta"]["sources"]} <= {v[0] for v in lh_whatson.AREAS[area]["SOURCES"].values()}


def test_harrogate_towns_come_from_the_venues():
    lh_whatson.configure("harrogate")
    events = base.ingest(scrape("harrogate"), None, TODAY)[0]["DATA"]["events"]
    by = {e["source"]: {x["town"] for x in events if x["source"] == e["source"]} for e in events}
    assert by["hcc"] == {"Harrogate"} and by["ripon-cathedral"] == {"Ripon"}


def test_highlights_only_from_ticketed_venues_and_capped():
    lh_whatson.configure("leeds")
    events = base.ingest(scrape("leeds"), None, TODAY)[0]["DATA"]["events"]
    hl = [e for e in events if e.get("highlight")]
    assert hl and len(hl) <= len(events) * base.HIGHLIGHT_MAX_SHARE
    assert {e["source"] for e in hl} <= lh_whatson.AREAS["leeds"]["HIGHLIGHT_SOURCES"]


def test_configure_switches_cleanly_between_areas():
    lh_whatson.configure("harrogate")
    assert base.TOWNS[0] == "Harrogate" and "hcc" in base.SOURCES
    lh_whatson.configure("leeds")
    assert base.TOWNS[0] == "City centre" and "hcc" not in base.SOURCES and base.FALLBACK_TOWN == "Across Leeds"


def test_carried_forward_topup_survives_a_day():
    lh_whatson.configure("harrogate")
    s = scrape("harrogate")
    prev, _ = base.ingest(s, None, TODAY)
    prev["DATA"]["events"].append({"title": "Sleeping Beauty", "group": "stage", "town": "Harrogate", "venue": "Harrogate Theatre",
                                   "date": "2026-12-20", "url": "https://www.harrogatetheatre.co.uk/", "source": "topup: Harrogate Theatre",
                                   "id": "abcdef0123"})
    nxt, _ = base.ingest(s, prev, TODAY)
    assert any(e["source"] == "topup: Harrogate Theatre" for e in nxt["DATA"]["events"])


@pytest.mark.parametrize("area", ["leeds", "harrogate"])
def test_shells_have_no_neath_text_and_the_right_towns(area):
    for page in ("whatson", "season", "big"):
        s = (HERE / "shells" / area / f"{page}.html").read_text(encoding="utf-8")
        assert not re.search(r"Neath|Port Talbot|npt-|Margam|Pontardawe|Aberavon", s), (area, page)
        towns = json.loads(re.search(r"const TOWNS=(\[[^\]]*\]);", s).group(1))
        assert towns[:len(lh_whatson.AREAS[area]["TOWNS"])] == lh_whatson.AREAS[area]["TOWNS"]
    w = (HERE / "shells" / area / "whatson.html").read_text(encoding="utf-8")
    for src in json.loads(re.search(r"const HERO_IMG=(\{[^\n]*\});", w).group(1)).values():
        assert (HERE / src.replace("heroes/", f"heroes/{area}/")).exists()
    assert 'id="townsRow" hidden' not in w        # both towns have place buttons (Leeds districts since 6 Dec 2026)


def test_make_shells_is_repeatable():
    before = {p: p.read_bytes() for p in (HERE / "shells").rglob("*.html")}
    subprocess.run([sys.executable, str(HERE / "make_shells.py")], check=True, capture_output=True)
    after = {p: p.read_bytes() for p in (HERE / "shells").rglob("*.html")}
    assert before == after


def test_leeds_districts_from_venues():
    d = lh_whatson.district_of
    assert d("Brudenell Social Club") == "Headingley & Kirkstall"
    assert d("The Wardrobe Leeds") == "City centre"
    assert d("Wavio Room Leeds LS1 6NU") == "City centre"
    assert d("The Duck & Drake") == "City centre"
    assert d("Tara Suite, Leeds Irish Centre") == "East Leeds"
    assert d("Otley Courthouse") == "Outer towns"
    assert d("Sports Park Weetwood") == "Headingley & Kirkstall"   # Leeds HC home games
    assert d("University Of Leeds") == "City centre"   # a trailing "Leeds" is dropped before matching
    assert d("Seven Arts") == "North Leeds"
    assert d("Leeds Libraries") == "Across Leeds"      # several branches: no single district
    assert d("") == d(None) == "Across Leeds"
    assert d("Somewhere Unknown") == "Across Leeds"


def test_leeds_ingest_spreads_listings_over_districts():
    lh_whatson.configure("leeds")
    events = base.ingest(scrape("leeds"), None, TODAY)[0]["DATA"]["events"]
    towns = {e["town"] for e in events}
    assert {"City centre", "Headingley & Kirkstall", "Across Leeds"} <= towns
    assert towns <= set(lh_whatson.AREAS["leeds"]["TOWNS"]) | {"Across Leeds"}
    assert len({e["id"] for e in events}) == len(events)
    lh_whatson.configure("harrogate")                  # Harrogate keeps its plain ingest
    assert base.ingest is lh_whatson.BASE_INGEST
