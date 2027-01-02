"""Tests for remembering the town (plan recommendation 1, 30 Nov 2026).  Run: python3 test_town.py

Runs townKey(), saveTown() and savedTab() from parts/app.js under node with a stand-in
localStorage, and checks every board's built page: the town buttons save, init reads the saved
town after any #town link, and East Kent and Plymouth no longer write the shared "dash-town" key.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402

APP = (HERE / "parts" / "app.js").read_text(encoding="utf-8")
SRC = APP[APP.index("function townKey("):APP.index("function init(")]
fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def run(path, store, body, blocked=False):
    ls = ("{getItem:function(){throw Error('blocked')},setItem:function(){throw Error('blocked')}}" if blocked else
          "{d:" + json.dumps(store) + ",getItem:function(k){return k in this.d?this.d[k]:null},setItem:function(k,v){this.d[k]=String(v)}}")
    prog = ("var localStorage=" + ls + ";var location={pathname:" + json.dumps(path) + "};"
            "var TABS=[['ramsgate','Ramsgate','ramsgate'],['margate','Margate','margate'],['am','Am','am']];"
            + SRC + "\nconsole.log(JSON.stringify((function(){" + body + "})()))")
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("node failed: " + r.stderr)
    return json.loads(r.stdout)


EK = "/dashboards/east-kent/weather/"
check("key is per board, index.html ignored",
      run(EK + "index.html", {}, "return townKey()") == "dash-town:" + EK)
check("saved town comes back",
      run(EK, {}, "saveTown('margate');var t=savedTab();return t&&t[0]") == "margate")
check("another board's saved town is not used",
      run(EK, {"dash-town:/dashboards/west-herts/weather/": "am"}, "var t=savedTab();return t?t[0]:null") is None)
check("unknown saved town: none",
      run(EK, {"dash-town:" + EK: "nowhere"}, "var t=savedTab();return t?t[0]:null") is None)
check("old shared key read only when asked (East Kent, Plymouth)",
      run(EK, {"dash-town": "margate"}, "var a=savedTab(),b=savedTab(1);return [a?a[0]:null,b?b[0]:null]") == [None, "margate"])
check("this board's key beats the old shared key",
      run(EK, {"dash-town": "margate", "dash-town:" + EK: "ramsgate"}, "var t=savedTab(1);return t[0]") == "ramsgate")
check("blocked storage: no error, no town",
      run(EK, {}, "saveTown('margate');var t=savedTab(1);return t?t[0]:null", blocked=True) is None)

FIX = {"west-herts": "west-herts-2026-11-22T1250", "ammanford": "ammanford-2026-11-22T1728",
       "neath-port-talbot": "neath-port-talbot-2026-11-22T1457", "tayside": "tayside-2026-11-22T1837",
       "east-kent": "east-kent-2026-11-22T1823", "plymouth": "plymouth-2026-11-26T0929"}
for area, fx in FIX.items():
    page, _ = build.build(area, HERE / "fixtures" / f"{fx}.json")
    legacy = area in ("east-kent", "plymouth")
    check(f"{area}: buttons save, init reads saved town after a #town link, no shared-key writes",
          "setTab(x.dataset.t);saveTown(x.dataset.t)" in page
          and ("[0]||savedTab(1);setTab(" if legacy else "[0]||savedTab();setTab(") in page
          and 'localStorage.setItem("dash-town"' not in page)

print("\nall ok" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
