#!/usr/bin/env python3
"""Helper for the six Leeds and Harrogate What's On pages: What's On, Season Ahead and Big Buttons for each town.

    python3 lh_whatson.py <leeds|harrogate> <command> ...

Commands and files are exactly those of neath-port-talbot/build/npt_whatson.py (unwrap, ingest, extract, check, apply):
this file only swaps in each town's settings (town buttons, scraper sources, which venues give "big nights") and then
runs that code, so a fix there reaches all three areas. The scraper is scrapekit/scrapers/lh_events.py; its source ids
are the keys of SOURCES below, and anything else in a state file is a top-up carried forward by ingest.

Leeds is split into districts (Sarah's choice, 6 Dec 2026). Leeds venues carry no district, so after ingest each
listing's "town" is set from its venue name with the table in leeds_districts.json; unknown or missing venues go under
"Across Leeds". This runs after ingest, so carried-forward top-ups are placed the same way.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "neath-port-talbot" / "build"))

import npt_whatson as base  # noqa: E402

LEEDS_DISTRICTS = json.loads((HERE / "leeds_districts.json").read_text(encoding="utf-8"))

AREAS = {
    "leeds": {
        "TOWNS": LEEDS_DISTRICTS["districts"],
        "TOWN_MAP": {d.lower(): d for d in LEEDS_DISTRICTS["districts"] + [LEEDS_DISTRICTS["fallback"]]},
        "FALLBACK_TOWN": LEEDS_DISTRICTS["fallback"],
        "SOURCES": {"leeds-inspired": ("Leeds Inspired", "listings"), "brudenell": ("Brudenell Social Club", "listings"),
                    "playhouse": ("Leeds Playhouse", "listings"), "operanorth": ("Opera North", "listings"),
                    "leeds-democracy": ("Leeds City Council meetings calendar", "council"),
                    "arena": ("First Direct Bank Arena", "listings"), "wharf-chambers": ("Wharf Chambers", "listings"),
                    "duck-n-drake": ("The Duck & Drake", "listings"), "irish-centre": ("Leeds Irish Centre", "listings"),
                    "smokestack": ("Smokestack", "listings"), "hpbc": ("Hyde Park Book Club", "listings"),
                    "wardrobe": ("The Wardrobe", "listings"),
                    "leeds-heritage": ("Leeds Heritage Theatres", "listings"),
                    "belgrave": ("Belgrave Music Hall", "listings"), "headrow-house": ("Headrow House", "listings"),
                    # Credit asked for by the guide (7 Dec 2026): the page's sources panel links its name to leedsgigguide.com.
                    "leeds-gig-guide": ("Leeds Gig Guide (Not a thing. CIC)", "listings"),
                    # Retired 14 Dec 2026 (see RETIRED in lh_events.py): listed so their old top-ups are dropped.
                    "topup: The Domino Club": ("The Domino Club", "listings"),
                    "topup: O2 Academy Leeds": ("O2 Academy Leeds", "listings"),
                    "skiddle": ("Skiddle", "listings"),
                    "tykes": ("Leeds Tykes", "listings"), "rhinos": ("Leeds Rhinos", "listings"),
                    "turfscout": ("TurfScout (Football Web Pages fixtures)", "listings"),
                    "leeds-hockey": ("England Hockey: Leeds HC", "listings")},
        # "arena" stays in SOURCES although lh_events.py stopped reading it on 7 Dec 2026: a source missing from
        # SOURCES is carried forward as a top-up, so removing it would keep the last arena events forever.
        # The city's own ticketed stages; Leeds Inspired is an aggregator, so it never picks a "big night".
        "HIGHLIGHT_SOURCES": {"playhouse", "operanorth", "brudenell", "arena", "wardrobe", "hpbc", "leeds-heritage"},
    },
    "harrogate": {
        "TOWNS": ["Harrogate", "Knaresborough", "Ripon", "Pateley Bridge"],
        "TOWN_MAP": {"harrogate": "Harrogate", "starbeck": "Harrogate", "bilton": "Harrogate", "pannal": "Harrogate",
                     "knaresborough": "Knaresborough", "ripon": "Ripon", "pateley bridge": "Pateley Bridge",
                     "nidderdale": "Pateley Bridge", "glasshouses": "Pateley Bridge"},
        "FALLBACK_TOWN": "Harrogate district",
        "SOURCES": {"hcc": ("Harrogate Convention Centre and Royal Hall", "listings"),
                    "ripon-cathedral": ("Ripon Cathedral", "listings"),
                    "ny-democracy": ("North Yorkshire Council meetings calendar", "council"),
                    "harrogate-theatre": ("Harrogate Theatre", "listings"), "pitcher-piano": ("Pitcher & Piano", "listings"),
                    "blues-bar": ("Blues Bar", "listings"), "katies": ("Katie O'Brien's", "listings"), "skiddle": ("Skiddle", "listings"),
                    "harrogate-tc": ("Harrogate Town Council meetings", "council"),
                    "knaresborough-tc": ("Knaresborough Town Council meetings", "council"),
                    "pateley-tc": ("Pateley Bridge Town Council meetings", "council"),
                    "turfscout": ("TurfScout (Football Web Pages fixtures)", "listings"),
                    "harrogate-hockey": ("England Hockey: Harrogate HC", "listings"),
                    "hhc-tournaments": ("Harrogate Hockey Club", "listings"),
                    "harrogate-bowls": ("Harrogate Bowling Club", "listings")},
        "HIGHLIGHT_SOURCES": {"hcc", "ripon-cathedral", "harrogate-theatre"},
    },
}
DISTRICT_AREAS = {"leeds": LEEDS_DISTRICTS}
BASE_INGEST = base.ingest


def venue_key(venue) -> str:
    """'The Wardrobe, Leeds LS1 7RZ' -> 'wardrobe'; punctuation becomes spaces so 'Duck & Drake' -> 'duck drake'."""
    v = re.sub(r"[^a-z0-9]+", " ", str(venue or "").lower()).strip()
    v = re.sub(r"\s+ls\d{1,2}(\s+\d[a-z]{2})?$", "", v)       # trailing postcode
    v = re.sub(r"^the\s+", "", v)
    v = re.sub(r"\s+leeds$", "", v)
    return v.strip()


def district_of(venue, table=LEEDS_DISTRICTS) -> str:
    key = venue_key(venue)
    if key:
        for phrase, district in table["contains"]:
            if phrase in key:
                return district
    return table["fallback"]


def _ingest_with_districts(table):
    def ingest(scrape, prev_state, today):
        state, note = BASE_INGEST(scrape, prev_state, today)
        for e in state["DATA"]["events"]:
            e["town"] = district_of(e.get("venue"), table)
            e["id"] = base.ev_id(e["date"], e["title"], e["town"])
        return state, note
    return ingest


def configure(area: str) -> None:
    for k, v in AREAS[area].items():
        setattr(base, k, v)
    base.ingest = _ingest_with_districts(DISTRICT_AREAS[area]) if area in DISTRICT_AREAS else BASE_INGEST


def main(argv) -> int:
    if len(argv) < 2 or argv[0] not in AREAS:
        print(__doc__)
        return 2
    configure(argv[0])
    cmd, rest = argv[1], argv[2:]
    if cmd == "ingest":
        base.cmd_ingest(rest)
    else:
        {"unwrap": base.cmd_unwrap, "extract": base.cmd_extract, "check": base.cmd_check, "apply": base.cmd_apply}[cmd](*rest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
