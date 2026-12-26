"""Tests for the "Air quality" box in Right now.  Run: python3 test_airtile.py

Observed 22 Dec 2026 on the Ammanford page: Swansea Roadside, the nearest station, had sent no
readings since 1 Dec, so the box said "n/a, index at Swansea Roadside" while the Air Quality
section on the same page skipped it and showed 2 (Low) at Port Talbot Margam. The box must use
the nearest station that has an index, as vizAir does.

Runs the air functions and renderGlance() from parts/app.js under node.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402

APP = (HERE / "parts" / "app.js").read_text(encoding="utf-8")


def part(start, end):
    return APP[APP.index(start):APP.index(end, APP.index(start))]


SRC = (part("function dist(", "function sunTimes(") + part("var AQLAB=", "function renderAir(")
       + part("function renderGlance(", "function renderTabs("))
# The page's own AQN, aqMean, aqIdx and aqBand live outside these slices, so plain stand-ins:
# the index is the reading itself, and a mean needs at least one reading.
STUB = """
var AQN=[["no2"],["o3"],["pm25"],["pm10"]],box={};
function aqMean(a){var v=a.filter(function(x){return x!=null});return v.length?v[v.length-1]:null}
function aqIdx(p,v){return v==null?0:v}
function aqBand(i){return i<4?1:i<7?2:3}
function $(id){return box}
function nowLondon(){return new Date(2026,11,22,9)}
function iso(){return "2026-12-22"}
var HOURLY=null,DAILY=[],BAKED_NOW={t:5,phrase:"Light drizzle"},RIVERS={st:[]},SITE={rng:"usual"};
var LAT=51.79,LON=-3.99,LOCK="am",AIRLL={S:[51.63,-3.95],P:[51.58,-3.77]};
"""
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def tile(stations):
    """The Air quality box's [value, note] text, or None when there is no box."""
    prog = STUB + "var AIR=" + json.dumps({"st": stations}) + ";" + SRC + """
renderGlance();
var m=box.innerHTML.match(/Air quality<\\/div><div class="gv ([^"]*)">([^<]*)<\\/div><div class="gs">([^<]*)</);
console.log(JSON.stringify(m?[m[2],m[3],m[1]]:null));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("node failed: " + r.stderr)
    return json.loads(r.stdout)


def st(key, name, v):
    return {"n": name, "k": key, "no2": [v], "pm10": [v], "pm25": [v]}


SWA, PT = "Swansea Roadside", "Port Talbot Margam"
check("nearest station silent: the next one with an index is used",
      tile([st("S", SWA, None), st("P", PT, 2)]) == ["Low 2", "index at " + PT, "dq1"])
check("nearest station reporting: it is used",
      tile([st("S", SWA, 1), st("P", PT, 2)]) == ["Low 1", "index at " + SWA, "dq1"])
check("the order in the data does not matter",
      tile([st("P", PT, 2), st("S", SWA, 1)]) == ["Low 1", "index at " + SWA, "dq1"])
check("one pollutant is enough for an index",
      tile([{"n": SWA, "k": "S", "no2": [None], "pm10": [3], "pm25": [None]}, st("P", PT, 2)]) == ["Low 3", "index at " + SWA, "dq1"])
check("every station silent: n/a at the nearest",
      tile([st("S", SWA, None), st("P", PT, None)]) == ["n/a", "index at " + SWA, ""])
check("no stations: no box", tile([]) is None)

# Ammanford's own dictionary only has "index at {P} Roadside", so any other station stayed in English
for area in ("ammanford", "neath-port-talbot"):
    settings = json.loads((HERE / "areas" / area / "settings.json").read_text(encoding="utf-8"))
    check(f"{area}: Welsh for the box's note, whichever station it names",
          build.welsh_extra(settings, area).get("index at {Q}") == "mynegai yn {Q}")

print("\nall ok" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
