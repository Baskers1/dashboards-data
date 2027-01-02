"""Tests for the Leeds and Harrogate weather pages.  Run: python3 test_lh_weather.py

Offline: everything runs on saved data. fixtures/sources-<area>-2026-12-03T2253.json is the
real scrapekit file of 3 Dec 2026 22:53 (fetch_audit dropped), and
weather-template/fixtures/<area>-2026-12-03T2253.json the blocks refresh_data.py made from it.
These tests live here, not in weather-template/, because the shared template tests must not
change for a new area (the live hourly tasks of six other boards run them).
"""
import copy
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WT = REPO / "weather-template"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(WT))
import build  # noqa: E402
import refresh_data  # noqa: E402
import lh_weather as lh  # noqa: E402

STAMP = "2026-12-03T2253"
NOW = datetime(2026, 12, 3, 23, 0, tzinfo=timezone.utc)
MARKERS = ("{{PART:", "{{BLOCK:", "{{CODE:", "{{SECTIONS}}", "{{JUMP}}", "{{ABOUT}}", "{{EXTRA}}", "{{H1}}", "{{TITLE}}")
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def src(area):
    return json.loads((HERE / "fixtures" / f"sources-{area}-{STAMP}.json").read_text(encoding="utf-8"))


def fixture(area):
    return WT / "fixtures" / f"{area}-{STAMP}.json"


def blocks(page, names):
    return {n: json.loads(t) for n, t in refresh_data.page_blocks(page, names).items()}


pages = {}
for area, title, places in (("leeds", "Leeds · Weather", ("Leeds city centre", "Headingley", "Roundhay", "Kirkstall")),
                            ("harrogate", "Harrogate · Weather", ("Harrogate", "Knaresborough", "Ripon", "Pateley Bridge"))):
    page, files = build.build(area, fixture(area))
    pages[area] = page
    settings = json.loads((WT / "areas" / area / "settings.json").read_text(encoding="utf-8"))
    check(f"{area}: builds with no marker left", not any(m in page for m in MARKERS))
    check(f"{area}: title and heading", f"<title>{title}</title>" in page and f"<h1>{title}</h1>" in page)
    has_walks = True     # both areas have walks since 4 Dec 2026; make_areas keeps an area without walks switched off
    check(f"{area}: inland sections only, in order",
          settings["sections"] == ["weather", "air", "rivers", "floods", "sewage"] + (["walks"] if has_walks else [])
          and all(f'aria-labelledby="{a}"' in page for a in ("w", "aq", "rl", "fl", "sw"))
          and not any(f'aria-labelledby="{a}"' in page for a in ("t", "bw"))
          and (f'aria-labelledby="k"' in page) == has_walks)
    check(f"{area}: four places, each with its own photo file", len(files) == 4 and all(f'src:"{k}"' in page for k in files))
    heroes = json.loads((WT / "areas" / area / "heroes.json").read_text(encoding="utf-8"))
    tabs = json.loads((WT / "areas" / area / "static" / "TABS.js").read_text(encoding="utf-8"))
    check(f"{area}: one photo per place", sorted(h[0] for h in heroes) == sorted(t[0] for t in tabs))
    check(f"{area}: every photo credits author, Commons page and a reusable licence",
          all({"alt", "cap", "by", "pg", "lic", "licurl"} <= {k for k, _ in h[1]["meta"]}
              and dict(h[1]["meta"])["pg"].startswith("https://commons.wikimedia.org/wiki/File:")
              and dict(h[1]["meta"])["lic"] in ("CC0", "CC BY 2.0", "CC BY-SA 2.0", "CC BY-SA 3.0", "CC BY-SA 4.0", "CC BY 4.0")
              for h in heroes))
    check(f"{area}: places named in TABS", [t[1] for t in tabs] == list(places))
    check(f"{area}: page is under 300 KB", len(page.encode("utf-8")) < 300_000)
    check(f"{area}: no West Herts or Thames Water wording",
          not any(w in page for w in ("Hertfordshire", "Thames Water", "Tring", "Chiltern ridges", "Croxley", "Colne")))
    check(f"{area}: Yorkshire Water credit and CC BY 4.0", "Contains Yorkshire Water storm overflow data" in page)
    check(f"{area}: Met Office credit and link", "Crown copyright" in page and "https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings" in page)
    if has_walks:
        walks = json.loads((WT / "areas" / area / "static" / "WALKS.js").read_text(encoding="utf-8"))
        wsets = json.loads((WT / "areas" / area / "static" / "WSETS.js").read_text(encoding="utf-8"))
        check(f"{area}: walks on, with a list for every place", "function drawWalks(){}" not in page
              and sorted(wsets) == sorted(t[0] for t in tabs) and all(wsets[t[0]] for t in tabs))
        check(f"{area}: every listed walk exists and has all fields",
              all(k in walks for s in wsets.values() for k in s)
              and all({"n", "u", "d", "w", "km", "h", "get", "t", "under"} <= set(w) for w in walks.values()))
        check(f"{area}: walk links are https and grades are the shared ones",
              all(w["u"][1].startswith("https://") for w in walks.values())
              and all(w["d"] in ("Easy", "Easy–Medium", "Medium", "Hard", "Not graded") for w in walks.values()))
    else:
        check(f"{area}: walks switched off, not broken", "function drawWalks(){}" in page and "\nvar WALKS={};" in page)
    check(f"{area}: live forecast and verdict line present", "function liveTown(k)" in page and "function renderVerdict(" in page)
    check(f"{area}: overflow names escaped", 'nm=function(r){return he(' in page and 'he(r[6]||"an unnamed watercourse")' in page)
    b = blocks(page, settings["data_blocks"])
    check(f"{area}: every gauge has 96 readings in the fixture", all(len(s["v"]) == 96 for s in b["RIVERS"]["st"]))
check("leeds: no Harrogate Woodlands block", "var HARW=" not in pages["leeds"] and "renderHarw" not in pages["leeds"])
check("harrogate: Harrogate Woodlands block and its renderer", "\nvar HARW={" in pages["harrogate"] and "function renderHarw(" in pages["harrogate"])
check("harrogate: Knaresborough's suspended gauge L2105 is not used", "L2105" not in pages["harrogate"].split("var RIVERS=")[1].split("\n")[0])

# refresh_data.py, page_script mode, on a page built from the fixture and the saved source:
# every block refreshed and the same as the fixture (it was made from this source)
for area in ("leeds", "harrogate"):
    settings = json.loads((WT / "areas" / area / "settings.json").read_text(encoding="utf-8"))
    out, lines = refresh_data.refresh(area, pages[area], src(area), NOW)
    want = json.loads(fixture(area).read_text(encoding="utf-8"))
    check(f"{area}: refresh_data refreshes every block", out is not None
          and all(f"{n} refreshed" in lines or f"{n} kept" in lines for n in settings["data_blocks"]))
    check(f"{area}: refresh_data gives the fixture's blocks again",
          out is not None and all(json.loads(out[n]) == json.loads(want[n]) for n in settings["data_blocks"] if n != "LOCS"))
    check(f"{area}: no notes on a clean hour", not [l for l in lines if not l.endswith((" refreshed", " kept"))])
    late = NOW + timedelta(hours=7)
    out2, lines2 = refresh_data.refresh(area, pages[area], src(area), late)
    check(f"{area}: data over 6 hours old writes nothing", out2 is None and "more than 6 h old" in lines2[0])

# first run: the live artifact is not a template page yet, so refresh_data starts from the seed
out, lines = refresh_data.refresh("leeds", "<html>not a template page</html>", src("leeds"), NOW, first_run=True)
check("leeds: first run starts from the real-data seed", out is not None and any("started from the seed" in l for l in lines))

# failures: each block keeps its old value and says why
s = src("harrogate")
s["results"]["river_ure_ripon"] = {"ok": False, "error": "HTTP 503", "url": "x"}
s["results"]["metoffice_warnings"] = {"ok": False, "error": "timeout", "url": "x"}
s["results"]["ukair_harw"] = {"ok": False, "error": "HTTP 500", "url": "x"}
s["results"]["air_2163"] = {"ok": False, "error": "HTTP 500", "url": "x"}
html, done, notes = lh.refresh("harrogate", pages["harrogate"], s, NOW)
old = blocks(pages["harrogate"], ["RIVERS", "METW", "HARW", "AIR"])
new = blocks(html, ["RIVERS", "METW", "HARW", "AIR"])
ure_old = next(x for x in old["RIVERS"]["st"] if x["id"] == "L2203")
ure_new = next(x for x in new["RIVERS"]["st"] if x["id"] == "L2203")
check("failed gauge keeps its last readings, with a note", ure_new["v"] == ure_old["v"] and any("L2203" in n for n in notes))
check("failed Met Office feed keeps the old list, with a note", new["METW"] == old["METW"] and any(n.startswith("METW left unchanged") for n in notes))
check("failed UK-AIR table keeps the old HARW, with a note", new["HARW"] == old["HARW"] and any(n.startswith("HARW left unchanged") for n in notes))
check("one failed Defra series keeps the old AIR, with a note", new["AIR"] == old["AIR"] and any(n.startswith("AIR left unchanged") for n in notes))
check("the other blocks still refresh", {"LOCS", "FLOODS", "SPILLS"} <= set(done))
s = src("leeds")
s["results"]["towns"]["data"] = s["results"]["towns"]["data"][:3]
_, done, notes = lh.refresh("leeds", pages["leeds"], s, NOW)
check("wrong number of forecast places leaves LOCS", "LOCS" not in done and any("LOCS left unchanged" in n for n in notes))

# Met Office RSS as scrapekit stores it (parsed as HTML: <link/> then the URL)
ta = (HERE / "fixtures" / "metoffice-ta-2026-12-03.html").read_text(encoding="utf-8")
items = lh.parse_metw(ta)
check("Met Office item read: title, description, warning link",
      len(items) == 1 and items[0]["t"] == "Yellow warning of fog affecting Central, Tayside & Fife"
      and items[0]["d"].endswith("valid from 1630 Thu 03 Dec to 0600 Fri 04 Dec")
      and items[0]["l"].startswith("https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings#?date=2026-12-03&id="))
empty = src("leeds")["results"]["metoffice_warnings"]["data"]["html"]
check("empty Met Office channel means no warnings", lh.parse_metw(empty) == [])
hostile = ta.replace("https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings#?date", "https://evil.example/x#?date", 1) \
    .replace("Yellow warning of fog affecting", "</script><script>alert(1)</script> Yellow", 1)
it = lh.parse_metw(hostile)[0]
check("a link off the Met Office site is replaced by the warnings page", it["l"] == lh.MO_LINK)
check("fetched text can never close the page's script", "</script>" not in lh.js(it) and json.loads(lh.js(it)) == it)
try:
    lh.parse_metw("<html>Access denied</html>")
    check("a page that is not the feed is refused", False)
except ValueError:
    check("a page that is not the feed is refused", True)

# Harrogate Woodlands row of the UK-AIR table
row = src("harrogate")["results"]["ukair_harw"]["data"]["html"]
h = lh.parse_harw(row)
check("HARW row read: PM2.5 and PM10 with index, NO2 and ozone not measured",
      h["pm25"] == [7, 1] and h["pm10"] == [11, 1] and h["no2"] is None and h["o3"] is None and h["when"] == "3 Dec, 22:00")
mid = lh.parse_harw(row.replace("03/12/2026<br/>22:00", "03/12/2026<br/>24:00"))
check("24:00 is midnight at the end of that day", mid["when"] == "4 Dec, 00:00")
try:
    lh.parse_harw(re.sub(r'(<span class="bg_low1 bold">)[^<]*', r"\1seven", row, count=1))
    check("an unreadable cell is refused", False)
except ValueError:
    check("an unreadable cell is refused", True)

print("\nall ok" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
