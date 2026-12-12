#!/usr/bin/env python3
"""Embed a social round-up (buzz JSON) into a Leeds or Harrogate What's On page.

usage: python3 -I embed_buzz.py <leeds|harrogate> BUZZ.json IN.html OUT.html

IN.html must be a joined single-file page (unwrap, then page_split_join.py join with the
page's data.json), exactly as the daily task prepares it. Split OUT.html again before
publishing: the split moves `const BUZZ` into data.json beside DATA, and the daily task's
join -> apply -> split carries it through untouched (test_embed_buzz_lh.py proves it).

The panel code, the injection and the re-runnable strip are Neath Port Talbot's
(neath-port-talbot/build/embed_buzz.py), so a fix there reaches every area. This file only
maps each item's towns onto the page's own town buttons with the area's TOWN_MAP from
lh_whatson.py (Harrogate: "Nidderdale" -> "Pateley Bridge"), so an item tagged with a
place that has no button still shows when its town is picked.
"""
import copy
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import lh_whatson  # noqa: E402  (puts neath-port-talbot/build on sys.path and imports npt_whatson)

base = lh_whatson.base

# This file has the same name as Neath Port Talbot's, so load that one by path: a plain
# "import embed_buzz" here would find this file first.
_spec = importlib.util.spec_from_file_location(
    "npt_embed_buzz", HERE.parents[2] / "neath-port-talbot" / "build" / "embed_buzz.py")
npt_embed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npt_embed)


def page_towns(area):
    a = lh_whatson.AREAS[area]
    return list(a["TOWNS"]) + [a["FALLBACK_TOWN"]]


def map_town(area, t):
    """A place name -> the page town it belongs to; unknown names are returned unchanged."""
    return lh_whatson.AREAS[area]["TOWN_MAP"].get(str(t).strip().lower(), t)


def normalise(area, buzz):
    """Copy of buzz with every town mapped onto the page's towns, duplicates removed, order kept."""
    b = copy.deepcopy(buzz)
    for key in ("themes", "complaints", "posts"):
        for x in b.get(key) or []:
            seen, out = set(), []
            for t in x.get("towns") or []:
                m = map_town(area, t)
                if m not in seen:
                    seen.add(m)
                    out.append(m)
            x["towns"] = out
    for x in b.get("places") or []:
        if x.get("town"):
            x["town"] = map_town(area, x["town"])
    return b


def unknown_towns(area, buzz):
    """Towns in a normalised buzz that are not buttons on the page (they only show under All)."""
    ok = set(page_towns(area))
    bad = set()
    for key in ("themes", "complaints", "posts"):
        for x in buzz.get(key) or []:
            bad |= {t for t in x.get("towns") or [] if t not in ok}
    bad |= {x["town"] for x in buzz.get("places") or [] if x.get("town") and x["town"] not in ok}
    return sorted(bad)


def embed(area, page, buzz):
    lh_whatson.configure(area)
    return npt_embed.embed(page, normalise(area, buzz))


def main(argv):
    if len(argv) != 4 or argv[0] not in lh_whatson.AREAS:
        print(__doc__)
        return 2
    area, buzz_path, src, dst = argv
    buzz = normalise(area, base.load_json(buzz_path))
    bad = unknown_towns(area, buzz)
    if bad:
        raise SystemExit(f"towns not on the {area} page: {', '.join(bad)} (add them to TOWN_MAP in lh_whatson.py)")
    out, big = embed(area, base.read(src), buzz)
    base.write(dst, out)
    print(f"embedded {area} buzz ({'big buttons' if big else 'wide'}): {len(buzz.get('themes') or [])} themes, "
          f"{len(buzz.get('places') or [])} places, {len(buzz.get('complaints') or [])} grumbles, "
          f"{len(buzz.get('posts') or [])} posts -> {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
