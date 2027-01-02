"""Tests for one forecast view per time scale (plan recommendation 10, 30 Nov 2026).  Run: python3 test_fold.py

Every board keeps the hourly chart and the day cards on show; the hour-by-hour list and the week
chart sit in closed folds, which are not shown when they would be empty. Both Welsh boards have
Welsh for the two fold labels.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402

fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


FIX = {"west-herts": "west-herts-2026-11-22T1250", "ammanford": "ammanford-2026-11-22T1728",
       "neath-port-talbot": "neath-port-talbot-2026-11-22T1457", "tayside": "tayside-2026-11-22T1837",
       "east-kent": "east-kent-2026-11-22T1823", "plymouth": "plymouth-2026-11-26T0929"}
for area, fx in FIX.items():
    page, _ = build.build(area, HERE / "fixtures" / f"{fx}.json")
    hours = re.search(r'<details class="more fold" id="hoursdet"><summary>[^<]+</summary><div class="hrs" id="hours"[^>]*></div></details>', page)
    week = re.search(r'id="days"[^>]*></div>\s*<details class="more fold" id="weekdet"><summary>[^<]+</summary><div id="vz-week"></div></details>', page)
    check(f"{area}: hourly list and week chart in closed folds, each once, week fold right after the day cards",
          bool(hours) and bool(week) and page.count('id="hours"') == 1 and page.count('id="vz-week"') == 1
          and "<details class=\"more fold\" id=\"hoursdet\" open" not in page)
    check(f"{area}: empty folds hidden", "details.fold:has(>#hours[hidden]),details.fold:has(>#vz-week:empty){display:none}" in page)

for area, fx in (("ammanford", "ammanford-2026-11-22T1728"), ("neath-port-talbot", "neath-port-talbot-2026-11-22T1457")):
    cyw = json.loads(json.loads((HERE / "fixtures" / f"{fx}.json").read_text(encoding="utf-8")).get("CYW", "{}"))
    cyw.update(build.welsh_extra(json.loads((HERE / "areas" / area / "settings.json").read_text(encoding="utf-8")), area))
    check(f"{area}: Welsh for both fold labels", all(k in cyw for k in ("Show the hour-by-hour list", "Show the week chart")))

print("\nall ok" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
