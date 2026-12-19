#!/usr/bin/env python3
"""Tests for the Ammanford flood block. Run: python3 test_build_floods.py (ends with 'all ok')."""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import refresh_weather as rw  # noqa: E402

LIVE = json.loads((HERE / "fixtures" / "nrw-warnings-2026-12-03T0957.json").read_text(encoding="utf-8"))
NOW = 1796292000000
bad = []


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {extra}"))
    if not cond:
        bad.append(name)


def feat(code, sev, desc, raised="1796260209403", text="Flooding is possible."):
    return {"type": "Feature", "properties": {"FWACODE": code, "SEVERITYVALUE": str(sev),
            "SEVERITY": "x", "DESCRIPTION": desc, "TIMERAISED": raised, "RIM_ENGLISH": text}}


def feed(*fs):
    return {"ok": True, "data": {"type": "FeatureCollection", "features": list(fs)}}


def floods(results, notes=None):
    return rw.build_floods(results, NOW, notes)


# 1. real feed of 3 Dec 2026: 38 items across Wales; the only one inside the Ammanford area list
#    is the Lower Towy flood alert (area 8.7 km away). The Ritec warning (Tenby) and the rest are elsewhere.
r = floods({"nrw_warnings": {"ok": True, "data": LIVE}})
check("live 3 Dec feed: exactly one item, the Lower Towy alert",
      [i[0] for i in r["items"]] == ["Flood alert: Lower Towy"], r)

# 2. a warning in the area is listed; one outside is not; 'no longer in force' is dropped
res = {"nrw_warnings": feed(
    feat("102FWF124A", 2, "River Amman at Ammanford"),
    feat("102WABF15", 4, "Rivers Loughor and Amman"),
    feat("102FWF144A", 2, "River Ritec at Tenby"),
    feat("102WAFF17", 3, "Upper Tawe"))}
r = floods(res)
titles = [i[0] for i in r["items"]]
check("in-area warning and alert listed, out-of-area and severity 4 dropped",
      titles == ["Flood warning: River Amman at Ammanford", "Flood alert: Upper Tawe"], titles)
check("block is stamped with this run's time", r["asofMs"] == NOW)
check("each item is [title, detail] with the raised time", all(len(i) == 2 and "Raised" in i[1] for i in r["items"]))

# 3. severity order: severe first, then warning, then alert
r = floods({"nrw_warnings": feed(feat("102WAFF17", 3, "Upper Tawe"),
                                 feat("102FWF125A", 1, "River Loughor at Ammanford and Llandybie"),
                                 feat("102FWF124A", 2, "River Amman at Ammanford"))})
check("severe, then warning, then alert", [i[0].split(":")[0] for i in r["items"]]
      == ["Severe flood warning", "Flood warning", "Flood alert"], r)

# 4. time stamps: old 'dd/mm/yyyy HH:MM' form works; junk never hides a live warning
r = floods({"nrw_warnings": feed(feat("102FWF124A", 2, "A", raised="03/12/2026 08:30"),
                                 feat("102FWF125A", 2, "B", raised="not a time"))})
check("old-style and bad time stamps do not drop warnings", len(r["items"]) == 2, r)
check("bad time stamp reads 'time not given'", any("time not given" in i[1] for i in r["items"]))

# 5. a malformed feature keeps the old block (None) and says why
notes = []
r = floods({"nrw_warnings": feed({"type": "Feature", "properties": {"DESCRIPTION": "x"}}),
            "flood_warnings": {"ok": True, "data": {"text": "x"}}}, notes)
check("malformed feature: block kept", r is None, r)
check("malformed feature: a note says why", any("not usable" in n for n in notes), notes)
r = floods({"nrw_warnings": feed(feat("102FWF124A", 9, "A"))}, [])
check("unknown severity: block kept", r is None, r)

# 5b. a missing area file must not crash the run: block kept, note says why
saved = rw.AREAS_FILE
rw.AREAS_FILE = HERE / "no-such-file.json"
notes = []
r = floods({"nrw_warnings": feed(feat("102FWF124A", 2, "A"))}, notes)
rw.AREAS_FILE = saved
check("missing area file: block kept, no crash", r is None and any("not usable" in n for n in notes), (r, notes))

# 6. no keyed feed: fall back to the page counts (singular and plural wording)
def page(txt):
    return {"flood_warnings": {"ok": True, "data": {"text": txt}}}
zero = "0 Severe\xa0​Flood\xa0​Warnings Severe Flooding 0 Flood\xa0​Warnings x 0 Flood\xa0​Alerts y"
check("no feed, page all clear: all clear", floods(page(zero)) == {"asofMs": NOW, "items": []})
one = "0 Severe\xa0​Flood\xa0​Warnings Severe 1 Flood\xa0​Warning x 4 Flood\xa0​Alerts y"
notes = []
check("no feed, page shows a warning: block kept", floods(page(one), notes) is None)
check("no feed: note names the missing source", any("nrw_warnings" in n for n in notes), notes)
check("no feed, cut-off or unreadable page: block kept", floods(page("Search by postcode")) is None)
check("no feed and no page: block kept", floods({}) is None)

# 7. the area file is sane
areas = json.loads((HERE / "amm_flood_areas.json").read_text(encoding="utf-8"))["areas"]
check("area file has the Ammanford, Llandeilo, Gwendraeth, Llanelli and Tawe areas",
      all(c in areas for c in ("102FWF124A", "102FWF125A", "102FWF132A", "102WABF14", "102WAFF24", "102WAFF17")))
check("River Neath area is not in the file", "102WAFF18" not in areas)

# 8. Welsh lines for the flood items (the page's Welsh engine looks them up by these keys)
PLACES = ["Llandeilo", "Llanelli", "Ammanford"]
items = {"items": [["Flood warning: River Towy between Llandeilo and Llangadog",
                    "Raised 3 Dec, 08:30 (UK time). Up to 2 m rise by 5 pm."],
                   ["Flood alert: Lower Towy", "Raised time not given (UK time)."],
                   ["Severe flood warning: River Tawe at Ystalyfera", "Raised 3 Dec, 09:00 (UK time)."]]}
cy = rw.flood_welsh(items, PLACES)
check("title: place swapped for {P}, NRW's Welsh area name used",
      cy.get("Flood warning: River Towy between {P} and Llangadog")
      == "Rhybudd llifogydd: Afon Tywi rwng Llandeilo a Lanwrda", cy)
check("detail: date and number placeholders, NRW English-only sentence, English text kept",
      cy.get("Raised {D} (UK time). Up to # m rise by # pm.")
      == "Cyhoeddwyd {D} (amser y DU). Mae'r wybodaeth ganlynol ar gael yn Saesneg yn unig. Up to # m rise by # pm.", cy)
check("detail with no text after the time", cy.get("Raised {D} (UK time).") == "Cyhoeddwyd {D} (amser y DU).", cy)
check("severe warning uses the severe Welsh wording",
      cy.get("Severe flood warning: River Tawe at Ystalyfera", "").startswith("Rhybudd llifogydd difrifol: "), cy)
check("area with no Welsh name from NRW keeps its English name",
      cy.get("Severe flood warning: River Tawe at Ystalyfera") == "Rhybudd llifogydd difrifol: River Tawe at Ystalyfera", cy)
check("'time not given' gets no Welsh time line (stays English)", not any("not given" in k for k in cy), cy)
check("alert title", cy.get("Flood alert: Lower Towy") == "Hysbysiad llifogydd: Tywi Isaf", cy)

page = ('x\nvar W={"Floods":"Llifogydd","Flood alert: Old":"stale","Raised {D} (UK time). Old":"stale",'
        '"Flood warnings":"x"}\nvar Y=1;"PL": ["Llandeilo"]')
html = rw.apply_flood_welsh(page, {"items": [["Flood alert: Lower Towy", "Raised 1 Dec, 07:32 (UK time)."]]})
w = json.JSONDecoder().raw_decode(html, html.index("var W=") + 6)[0]
check("old flood lines dropped, other lines kept, new lines added",
      "Flood alert: Old" not in w and not any("Old" in k for k in w) and w["Floods"] == "Llifogydd"
      and w["Flood warnings"] == "x" and w["Flood alert: Lower Towy"] == "Hysbysiad llifogydd: Tywi Isaf", w)
try:
    rw.apply_flood_welsh('x\nvar W={}\n', {"items": []})
    check("page without a place list raises ValueError", False)
except ValueError:
    check("page without a place list raises ValueError", True)

print("\nFAIL: " + ", ".join(bad) if bad else "\nall ok")
sys.exit(1 if bad else 0)
