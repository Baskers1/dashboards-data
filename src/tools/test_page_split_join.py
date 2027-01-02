"""Tests for tools/page_split_join.py.   python3 -m pytest -q test_page_split_join.py"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import page_split_join as psj

HERE = Path(__file__).resolve().parent
BIG = {"rows": [{"n": i, "t": "row </script> <b> " + "x" * 40} for i in range(60)]}

# One big main script holding the data: the default mode (What's On, Community Watch ...)
ONE = ("<!doctype html><html><head><meta charset=utf8></head><body>\n<p id=o></p>\n<script>\n"
       "const DATA=" + json.dumps(BIG).replace("</", "<\\/") + ";\n"
       "const SMALL={\"a\": 1};\n"
       "document.getElementById('o').textContent=DATA.rows.length+'/'+SMALL.a;\n"
       + "// padding\n" * 50 + "</script>\n</body></html>")

# Weather-board shape: an early script, the app script with data, a dictionary script whose
# data line ends with "," and a chart script (with an id) that needs the app script first.
MANY = ("<!doctype html><html><head><meta charset=utf8></head><body>\n<p id=o></p>\n"
        "<script>\nwindow.EARLY=1;\n</script>\n"
        "<script>\nvar LOCS=" + json.dumps(BIG).replace("</", "<\\/") + ";\nfunction app(){return LOCS.rows.length;}\n</script>\n"
        "<script>\nvar W=" + json.dumps({"k" + str(i): "Cymraeg " * 5 for i in range(60)}) + ",CYL={\"a\":1};\n</script>\n"
        "<script id=\"viz-js\">\ndocument.getElementById('o').textContent=app()+'/'+Object.keys(W).length+'/'+CYL.a+'/'+EARLY;\n</script>\n"
        "<script src=\"x.js\"></script>\n"
        "</body></html>")


def run(*args):
    return subprocess.run([sys.executable, str(HERE / "page_split_join.py"), *map(str, args)],
                          capture_output=True, text=True)


def test_default_mode_round_trip(tmp_path):
    (tmp_path / "p.html").write_text(ONE)
    assert run("split", tmp_path / "p.html", tmp_path / "s").returncode == 0
    doc = json.loads((tmp_path / "s/data.json").read_text())
    assert doc["_pd"] == {"v": 1, "prefix": {"DATA": "const DATA="}}
    idx = (tmp_path / "s/index.html").read_text()
    assert psj.OPEN_MAIN in idx and "data-pd-run" not in idx
    assert run("join", tmp_path / "s/index.html", tmp_path / "s/data.json", tmp_path / "j.html").returncode == 0
    j = (tmp_path / "j.html").read_text()
    assert psj.MARK not in j and "window.__PD" not in j
    assert json.loads(j.split("const DATA=")[1].split(";\n")[0]) == BIG


def test_all_scripts_defers_from_first_data_script_and_keeps_attributes(tmp_path):
    (tmp_path / "p.html").write_text(MANY)
    r = run("split", "--all-scripts", tmp_path / "p.html", tmp_path / "s")
    assert r.returncode == 0, r.stdout + r.stderr
    doc = json.loads((tmp_path / "s/data.json").read_text())
    assert doc["_pd"]["v"] == 2 and doc["_pd"]["mode"] == "all"
    assert set(doc) - {"_pd"} == {"LOCS", "W"} and doc["_pd"]["sep"] == {"LOCS": ";", "W": ","}
    idx = (tmp_path / "s/index.html").read_text()
    assert "<script>\nwindow.EARLY=1;" in idx                       # before the first data script: runs at once
    assert idx.count('<script type="text/plain" data-pd-run>') == 2  # app script and dictionary script
    assert '<script type="text/plain" data-pd-run id="viz-js">' in idx
    assert '<script src="x.js"></script>' in idx                     # external scripts untouched
    assert "var W=window.__PD.W,CYL={\"a\":1};" in idx               # only W moves


def test_all_scripts_join_restores_every_script(tmp_path):
    (tmp_path / "p.html").write_text(MANY)
    run("split", "--all-scripts", tmp_path / "p.html", tmp_path / "s")
    assert run("join", tmp_path / "s/index.html", tmp_path / "s/data.json", tmp_path / "j.html").returncode == 0
    j = (tmp_path / "j.html").read_text()
    assert psj.MARK not in j and "data-pd-run" not in j and "window.__PD" not in j
    assert '<script id="viz-js">' in j
    assert json.loads(j.split("var LOCS=")[1].split(";\n")[0]) == BIG
    # split -> join -> split gives the same files
    run("split", "--all-scripts", tmp_path / "j.html", tmp_path / "s2")
    for f in ("index.html", "data.json"):
        assert (tmp_path / "s" / f).read_bytes() == (tmp_path / "s2" / f).read_bytes()


def test_all_scripts_refuses_a_split_page(tmp_path):
    (tmp_path / "p.html").write_text(MANY)
    run("split", "--all-scripts", tmp_path / "p.html", tmp_path / "s")
    r = run("split", "--all-scripts", tmp_path / "s/index.html", tmp_path / "s2")
    assert r.returncode != 0 and "already split" in (r.stdout + r.stderr)


def test_all_scripts_page_runs_in_order(tmp_path):
    """Run both pages' scripts the way a browser would (in order), with data.json loaded."""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    import functools, http.server, socketserver, threading
    (tmp_path / "p.html").write_text(MANY)
    run("split", "--all-scripts", tmp_path / "p.html", tmp_path / "s")
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    h.log_message = lambda *a: None
    srv = socketserver.TCPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            texts = []
            for path in ("p.html", "s/index.html"):
                p = b.new_page()
                errs = []
                p.on("pageerror", lambda e: errs.append(str(e)))
                p.goto(f"http://127.0.0.1:{srv.server_address[1]}/{path}", wait_until="networkidle")
                assert not errs, errs
                texts.append(p.inner_text("#o"))
            b.close()
    finally:
        srv.shutdown()
    assert texts[0] == texts[1] == "60/60/1/1"
