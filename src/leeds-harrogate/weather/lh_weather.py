"""Shared refresh code for the "Leeds · Weather" and "Harrogate · Weather" pages.

The two pages are separate weather-template areas (weather-template/areas/leeds and
.../harrogate) with their own scrapekit files (scrapekit/out/leeds.json, harrogate.json).
Both have the same kinds of data, so the rules live here once; refresh_leeds.py and
refresh_harrogate.py name the area and are what each area's refresh.json points to
(mode "page_script": refresh(page, src, now) returns the page with its blocks replaced).

Blocks (each a single `var NAME=` line on the page):
  LOCS    Open-Meteo forecast for the four places, results["towns"], in LOCS order
  AIR     Defra UK-AIR hourly series (SOS API): Leeds Centre and Leeds Headingley Kerbside
  RIVERS  Environment Agency 15-minute levels, 96 readings per gauge
  FLOODS  Environment Agency flood alerts and warnings in the area's radius
  SPILLS  Yorkshire Water storm overflows (Stream hub, CC BY 4.0)
  METW    Met Office weather warnings for Yorkshire & Humber (RSS)
  HARW    Harrogate only: Harrogate Woodlands row of the UK-AIR Yorkshire & Humber table
          (24-hour running means of PM2.5 and PM10; the station is not in the SOS API)
A block whose source failed keeps its old value and a note says why. Nothing is invented:
a gauge with no readings this hour keeps its last ones; an empty Met Office channel means
no warnings, but a failed fetch keeps the old list and says so.

    python3 refresh_leeds.py page.html leeds.json out.html
"""

from __future__ import annotations

import html as htmllib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scrapekit" / "scrapers"))
sys.path.insert(0, str(REPO / "weather-template"))
from om_rows import fetched_of, ok, place_block, read_line, stamp  # noqa: E402
import refresh_data as rd  # noqa: E402  (rivers, floods, spills: the template's own rules)

LON = ZoneInfo("Europe/London")
MAX_AGE_H = 6
MO_LINK = "https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings"

AREAS = {
    "leeds": {
        "air": {"L": {"no2": "303", "o3": "305", "pm10": "2159", "pm25": "2163"},
                "K": {"no2": "298", "pm10": "2154", "pm25": "2157"}},
        "rivers": {"L1707": "river_aire_crown_point", "L1708": "river_aire_kirkstall",
                   "L17022": "meanwood_beck", "L17013": "wyke_beck_gipton"},
        "harw": False,
    },
    "harrogate": {
        "air": {"L": {"no2": "303", "o3": "305", "pm10": "2159", "pm25": "2163"},
                "K": {"no2": "298", "pm10": "2154", "pm25": "2157"}},
        "rivers": {"F2120": "river_crimple_burn_bridge", "F2106": "river_nidd_birstwith",
                   "L2203": "river_ure_ripon", "F2216": "river_skell_alma_weir",
                   "L2107": "river_nidd_pateley_bridge"},
        "harw": True,
    },
}


def js(value) -> str:
    """JSON for a line inside <script>: '<', '>' and '&' escaped so fetched text can never
    close the script element. json.loads reads it back unchanged."""
    s = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def put(lines: list[str], name: str, value) -> None:
    idx = [i for i, l in enumerate(lines) if l.startswith(f"var {name}=")]
    if len(idx) != 1:
        raise ValueError(f"{name}: expected one 'var {name}=' line, found {len(idx)}")
    lines[idx[0]] = f"var {name}={js(value)};"


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def build_locs(old: dict, results: dict, today: str, when: str, now: datetime) -> dict:
    places = ok(results, "towns")
    if not isinstance(places, list) or len(places) != len(old):
        raise ValueError(f"Open-Meteo 'towns' did not return {len(old)} places")
    out = {}
    for key, om in zip(old, places):  # LOCS order is the request order
        out[key] = {k: v for k, v in old[key].items() if k not in ("baked", "now", "hourly")}
        out[key].update(place_block(om, today, when, now=now))
    return out


def build_air(old: dict, results: dict, series: dict) -> dict | None:
    """28 hourly values per pollutant ending at the newest Defra hour; None if a series failed
    or every value is missing (the old block then stays)."""
    got = {}
    for k, pols in series.items():
        for pol, sid in pols.items():
            vals = (ok(results, f"air_{sid}") or {}).get("values")
            if vals is None:
                return None
            got[(k, pol)] = {v["timestamp"]: (v["value"] if v["value"] is not None and v["value"] >= 0 else None)
                             for v in vals}
    stamps = [t for s in got.values() for t, v in s.items() if v is not None]
    if not stamps:
        return None
    newest = max(stamps)
    grid = [newest - 3600_000 * (27 - j) for j in range(28)]
    st = []
    for s in old["st"]:
        s = dict(s)
        for pol in series.get(s["k"], {}):
            s[pol] = [got[(s["k"], pol)].get(g) for g in grid]
        st.append(s)
    return {**old, "last": newest, "when": stamp(datetime.fromtimestamp(newest / 1000, timezone.utc)), "st": st}


def _text(fragment: str) -> str:
    fragment = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", fragment, flags=re.S)
    fragment = re.sub(r"<!--\[CDATA\[(.*?)\]\]-->", r"\1", fragment, flags=re.S)
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_metw(markup: str) -> list[dict]:
    """Met Office RSS items from the channel markup scrapekit stores. scrapekit parses the
    feed as HTML, so <link> arrives empty with its URL as the text after it. Raises if the
    markup is not the warnings channel at all."""
    if "<channel" not in markup or "Met Office warnings" not in markup:
        raise ValueError("not the Met Office warnings channel")
    items = []
    for body in re.findall(r"<item\b[^>]*>(.*?)</item>", markup, flags=re.S | re.I):
        title = _text((re.search(r"<title>(.*?)</title>", body, re.S | re.I) or [None, ""])[1])
        desc = _text((re.search(r"<description>(.*?)</description>", body, re.S | re.I) or [None, ""])[1])
        m = re.search(r"<link\s*/?>\s*(?:</link>)?\s*(https://[^\s<]+)", body, re.I) or \
            re.search(r"<link>\s*(https://[^\s<]+)\s*</link>", body, re.I)
        link = htmllib.unescape(m.group(1)) if m else ""
        if not link.startswith("https://www.metoffice.gov.uk/"):
            link = MO_LINK
        if not title:
            raise ValueError("a warning item has no title")
        items.append({"t": title[:200], "d": desc[:400], "l": link})
    return items


def build_metw(results: dict, now_ms: int) -> dict | None:
    data = ok(results, "metoffice_warnings")
    if data is None or not isinstance(data.get("html"), str):
        return None
    return {"asofMs": now_ms, "items": parse_metw(data["html"])}


_CELL = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S | re.I)


def parse_harw(markup: str) -> dict:
    """The Harrogate Woodlands row of the UK-AIR region table: columns are ozone (8-hour
    running mean), NO2 (hourly), SO2 (15-minute max), PM2.5 and PM10 (24-hour running means),
    then the date and hour. 'n/m' (not measured) and 'n/a' become null."""
    if "site_id=HARW" not in markup or "Harrogate Woodlands" not in markup:
        raise ValueError("not the Harrogate Woodlands row")
    cells = [_text(c) for c in _CELL.findall(markup)]
    if len(cells) != 7:
        raise ValueError(f"expected 7 cells in the row, found {len(cells)}")

    def val(c):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*\((\d+)\s*([A-Za-z ]+)\)(?:\s*\*\d)?", c)
        if m:
            return [float(m.group(1)) if "." in m.group(1) else int(m.group(1)), int(m.group(2))]
        if re.fullmatch(r"n/[am](?:\s*\*\d)?", c):
            return None
        raise ValueError(f"unreadable cell {c!r}")

    m = re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})\s+(\d\d):(\d\d)", cells[6])
    if not m:
        raise ValueError(f"unreadable time {cells[6]!r}")
    d, mo, y, hh, mm = map(int, m.groups())
    # UK-AIR states its data in GMT and writes 24:00 for midnight at the end of a day
    at = datetime(y, mo, d, 0, mm, tzinfo=timezone.utc) + timedelta(hours=hh)
    return {"asofMs": ms(at), "when": stamp(at), "o3": val(cells[1]), "no2": val(cells[2]),
            "pm25": val(cells[4]), "pm10": val(cells[5])}


def build_harw(results: dict) -> dict | None:
    data = ok(results, "ukair_harw")
    if data is None or not isinstance(data.get("html"), str):
        return None
    return parse_harw(data["html"])


def refresh(area: str, html: str, src: dict, now: datetime) -> tuple[str, list[str], list[str]]:
    """(new html, refreshed block names, notes)."""
    cfg = AREAS[area]
    results, notes, done = src["results"], [], []
    lines = html.split("\n")
    today = now.astimezone(LON).date().isoformat()
    now_ms = ms(datetime.fromisoformat(src["fetched_at"]))  # when the data was fetched

    try:
        put(lines, "LOCS", build_locs(read_line(lines, "LOCS"), results, today, stamp(fetched_of(src)), now))
        done.append("LOCS")
    except ValueError as exc:
        notes.append(f"weather: {exc}; LOCS left unchanged")

    def guarded(name, fn, *args):  # one malformed body must not stop the other blocks
        try:
            return fn(*args)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{name} not refreshed: {type(exc).__name__}: {exc}; block left as it was")
            return None

    air = guarded("AIR", build_air, read_line(lines, "AIR"), results, cfg["air"])
    if air is None:
        notes.append("AIR left unchanged: a Defra series failed or every reading was missing")
    else:
        put(lines, "AIR", air)
        done.append("AIR")

    old_rivers = read_line(lines, "RIVERS")
    rivers, rnotes = rd.rivers(old_rivers, results, cfg["rivers"], now_ms)
    notes.extend(rnotes)
    if any(s.get("v") for s in rivers["st"]):
        put(lines, "RIVERS", rivers)
        done.append("RIVERS")
    else:
        notes.append("RIVERS left unchanged: no gauge has any reading")

    floods, fnotes = rd.floods(read_line(lines, "FLOODS"), results, "flood_warnings", now_ms)
    notes.extend(fnotes)
    if not fnotes:
        put(lines, "FLOODS", floods)
        done.append("FLOODS")

    old_spills = read_line(lines, "SPILLS")
    names = json.loads((REPO / "weather-template" / "areas" / area / "static" / "AREAS.js").read_text(encoding="utf-8"))
    spills, snotes = rd.spills(old_spills, results, {"source": "storm_overflows", "keep": ""}, names)
    if spills is not old_spills:
        put(lines, "SPILLS", spills)
        done.append("SPILLS")
    new_ids = [n for n in snotes if n.startswith("new overflow")]
    notes.extend(n for n in snotes if not n.startswith("new overflow"))
    if new_ids:
        notes.append(f"{len(new_ids)} overflow(s) not named in AREAS.js yet, shown by position: "
                     + "; ".join(n.split(":")[0].removeprefix("new overflow ") for n in new_ids[:10]))

    metw = guarded("METW", build_metw, results, now_ms)
    if metw is None:
        notes.append("METW left unchanged: metoffice_warnings failed or could not be read")
    else:
        put(lines, "METW", metw)
        done.append("METW")

    if cfg["harw"]:
        harw = guarded("HARW", build_harw, results)
        if harw is None:
            notes.append("HARW left unchanged: ukair_harw failed or could not be read")
        else:
            put(lines, "HARW", harw)
            done.append("HARW")
    return "\n".join(lines), done, notes


def main(area: str, argv: list[str]) -> int:
    page, srcp, outp = argv[1:4]
    src = json.loads(Path(srcp).read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    age = now - datetime.fromisoformat(src["fetched_at"])
    print(f"source fetched_at {src['fetched_at']} ({age.total_seconds() / 3600:.1f} h old); "
          f"failed: {src.get('sources_failed')}")
    if age > timedelta(hours=MAX_AGE_H):
        print(f"source is more than {MAX_AGE_H} hours old: nothing refreshed")
        return 2
    html, done, notes = refresh(area, Path(page).read_text(encoding="utf-8"), src, now)
    for n in notes:
        print("note:", n)
    if "LOCS" not in done:
        print("weather not refreshed: page not written")
        return 2
    Path(outp).write_text(html, encoding="utf-8")
    print("refreshed:", ", ".join(done))
    return 0
