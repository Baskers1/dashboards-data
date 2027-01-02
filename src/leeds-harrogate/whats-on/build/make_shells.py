#!/usr/bin/env python3
"""Write the Leeds and Harrogate What's On page templates (shells) from the Neath Port Talbot ones.

    python3 make_shells.py

Reads neath-port-talbot/build/shells/{whatson,season,big}.html and writes
leeds-harrogate/whats-on/build/shells/<area>/{whatson,season,big}.html, plus the place photos the pages show,
copied from the weather boards (weather-template/areas/<area>/heroes/, credits in its heroes.json) to
leeds-harrogate/whats-on/build/heroes/<area>/. Only wording that names Neath Port Talbot, its towns, its photos and its
browser-storage keys changes; every swap must match exactly as often as expected, so a changed Neath shell stops this
script rather than leaving Neath text on a Leeds page. Rerunning gives the same files.
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
NPT = REPO / "neath-port-talbot" / "build" / "shells"
WT = REPO / "weather-template" / "areas"
sys.path.insert(0, str(HERE))
import lh_whatson  # noqa: E402

AREAS = {
    "leeds": {
        "name": "Leeds", "label": "Leeds",
        "lede": "Concerts, gigs, shows, films, talks and community events across Leeds.",
        "foot": "listings gathered from venue sites, Leeds Inspired (Leeds City Council's culture listings) and the "
                "council's meetings calendar across Leeds",
        # Districts (6 Dec 2026): the weather boards have photos for the city centre, Headingley and Roundhay;
        # the other districts show the city-centre photo.
        "hero_default": "leeds",
        "hero_of": {"City centre": "leeds", "Headingley & Kirkstall": "headingley", "North Leeds": "roundhay",
                    "Across Leeds": "leeds"},
        "heroes": {"leeds": "cc", "headingley": "hd", "roundhay": "rh"},   # page photo key -> weather board place id
    },
    "harrogate": {
        "name": "Harrogate", "label": "Harrogate district",
        "lede": "Concerts, shows, films and community events in Harrogate, Knaresborough, Ripon and Pateley Bridge.",
        "foot": "listings gathered from venue sites and North Yorkshire Council's meetings calendar across the "
                "Harrogate district",
        "hero_default": "harrogate",
        "hero_of": {"Harrogate": "harrogate", "Knaresborough": "knaresborough", "Ripon": "ripon",
                    "Pateley Bridge": "pateley-bridge", "Harrogate district": "harrogate"},
        "heroes": {"harrogate": "hg", "knaresborough": "kn", "ripon": "rp", "pateley-bridge": "pb"},
    },
}
NPT_TOWNS = ["Neath", "Port Talbot", "Pontardawe", "Margam", "Aberavon", "Briton Ferry", "Skewen", "Glynneath", "Ystalyfera"]


def sub(s, old, new, count=1, name=""):
    n = s.count(old)
    if n != count:
        raise SystemExit(f"{name}: expected {count} of {old[:70]!r}, found {n}")
    return s.replace(old, new)


def resub(s, pattern, new, count=1, name=""):
    out, n = re.subn(pattern, lambda m: new, s, flags=re.S)
    if n != count:
        raise SystemExit(f"{name}: expected {count} match of /{pattern[:60]}/, found {n}")
    return out


def js(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def credit(meta):
    m = dict(meta)
    a = lambda u, t: f'<a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(t)}</a>'  # noqa: E731
    return f"Photo: {html.escape(m['cap'])}, by {html.escape(m['by'])}, {a(m['licurl'], m['lic'])}, via {a(m['pg'], m.get('site', 'Wikimedia Commons'))}"


def heroes(area, cfg):
    """Copy the place photos and return (HERO_IMG, HERO_CREDITS)."""
    meta = {k: v for k, v in json.loads((WT / area / "heroes.json").read_text(encoding="utf-8"))}
    files = {k: (WT / area / "heroes").glob("*.jpg") for k in meta}
    out = HERE / "heroes" / area
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    img, cred = {}, {}
    weather_files = {"cc": "leeds-city-centre", "hd": "headingley", "rh": "roundhay", "ks": "kirkstall",
                     "hg": "harrogate", "kn": "knaresborough", "rp": "ripon", "pb": "pateley-bridge"}
    for key, place in cfg["heroes"].items():
        src = WT / area / "heroes" / f"{weather_files[place]}.jpg"
        shutil.copyfile(src, out / f"{key}.jpg")
        img[key] = f"heroes/{key}.jpg"
        cred[key] = credit(meta[place]["meta"])
    del files
    return img, cred


def common(s, area, cfg, name):
    towns = lh_whatson.AREAS[area]["TOWNS"]
    fb = lh_whatson.AREAS[area]["FALLBACK_TOWN"]
    page_towns = towns + ([fb] if fb not in towns else [])
    s = sub(s, 'aria-label="Neath Port Talbot events — featured town"', f'aria-label="{cfg["label"]} events — featured town"', name=name)
    s = sub(s, 'id="heroEyebrow">Neath Port Talbot</div>', f'id="heroEyebrow">{cfg["label"]}</div>', name=name)
    s = sub(s, '<div class="towns">' + " · ".join(f"<b>{t}</b>" for t in NPT_TOWNS) + "</div>",
            '<div class="towns">' + " · ".join(f"<b>{t}</b>" for t in towns) + "</div>", name=name)
    s = resub(s, r'const TOWNS=\[[^\]]*\];', f"const TOWNS={js(page_towns)};", name=name)
    img, cred = heroes(area, cfg)
    s = resub(s, r'const HERO_IMG=\{[^\n]*\};', f"const HERO_IMG={js(img)};", name=name)
    s = resub(s, r'const HERO_CREDITS=\{[^\n]*\};', f"const HERO_CREDITS={js(cred)};", name=name)
    s = resub(s, r'const HERO_OF=\{[^\n]*\};', f"const HERO_OF={js(cfg['hero_of'])};", name=name)
    s = sub(s, 'const k=HERO_OF[one]||"margam";', f'const k=HERO_OF[one]||"{cfg["hero_default"]}";', name=name)
    s = sub(s, '$("#heroEyebrow").textContent=one?one:"Neath Port Talbot";',
            f'$("#heroEyebrow").textContent=one?one:"{cfg["label"]}";', name=name)
    for k in ("saved", "range", "src"):
        s = sub(s, f'"npt-{k}"', f'"lh-{area}-{k}"', count=s.count(f'"npt-{k}"') or 1, name=name)
    s = sub(s, '${t==="Neath Port Talbot"?"Everywhere":t}', f'${{t==="{fb}"?"Everywhere":t}}', name=name)
    s = sub(s, '["Neath Port Talbot","Wales-wide"].includes(x.area)', f'["{fb}"].includes(x.area)', name=name)
    s = sub(s, '"Neath Port Talbot · the next few weeks":"Neath Port Talbot · the season ahead"',
            f'"{cfg["label"]} · the next few weeks":"{cfg["label"]} · the season ahead"', name=name)
    s = sub(s, "listings gathered from venue sites, the council's what's-on pages and an events aggregator across Neath Port Talbot",
            "listings gathered from " + cfg["foot"].removeprefix("listings gathered from "), name=name)
    s = sub(s, '<style id="npt-lang">', '<style id="lh-lang">', name=name)
    s = sub(s, '<style id="npt-fix">', '<style id="lh-fix">', name=name)
    if len(towns) < 2:      # one place: the town buttons would only say "Leeds"
        s = sub(s, '<div class="row" id="townsRow">', '<div class="row" id="townsRow" hidden>', name=name)
    return s


# Hockey listings get a hockey stick and ball (Sarah, 6 Dec 2026). Checked before football, whose pattern has \bFC\b.
HOCKEY_SVG = ('<path d="M16.5 2.5 10.3 16.6a3.4 3.4 0 0 1-6.3-.6V14"/>'   # field hockey stick: shaft and J hook
              '<circle cx="18" cy="18.6" r="2.3"/>')


def hockey_icon(s, name):
    s = sub(s, "sp_football:'", f"sp_hockey:'{HOCKEY_SVG}',\nsp_football:'", name=name)
    return sub(s, 'const SPORT_KW=[["rugby",', 'const SPORT_KW=[["hockey",/hockey/i],["rugby",', name=name)


def make(area, cfg):
    out = HERE / "shells" / area
    out.mkdir(parents=True, exist_ok=True)
    for page, title in (("whatson", "What's On"), ("season", "Season Ahead")):
        s = (NPT / f"{page}.html").read_text(encoding="utf-8")
        s = sub(s, f"<title>Neath Port Talbot · {title}</title>", f"<title>{cfg['name']} · {title}</title>", name=page)
        s = common(s, area, cfg, f"{area}/{page}")
        (out / f"{page}.html").write_text(s, encoding="utf-8")
    s = (NPT / "big.html").read_text(encoding="utf-8")
    n = f"{area}/big"
    s = sub(s, "<title>Neath Port Talbot · What's On (big buttons)</title>", f"<title>{cfg['name']} · What's On (big buttons)</title>", name=n)
    s = sub(s, "Concerts, shows, films, markets and community events in Neath, Port Talbot, Pontardawe and around Neath Port Talbot.",
            cfg["lede"], name=n)
    s = resub(s, r'const TOWNS=\[[^\]]*\];', f"const TOWNS={js(lh_whatson.AREAS[area]['TOWNS'])};", name=n)
    for k in ("tab", "town", "kind", "big"):
        s = s.replace(f'"npt-bb-{k}"', f'"lh-{area}-bb-{k}"')
    if len(lh_whatson.AREAS[area]["TOWNS"]) < 2:
        s = sub(s, '<section class="step" aria-labelledby="townLbl">', '<section class="step" aria-labelledby="townLbl" hidden>', name=n)
        s = sub(s, '<h2 id="whenLbl">2. When?</h2>', '<h2 id="whenLbl">1. When?</h2>', name=n)
        s = sub(s, '<h2 id="kindLbl">3. What would you like to see?</h2>', '<h2 id="kindLbl">2. What would you like to see?</h2>', name=n)
    (out / "big.html").write_text(s, encoding="utf-8")
    for f in ("whatson", "season", "big"):
        t = (out / f"{f}.html").read_text(encoding="utf-8")
        t = hockey_icon(t, f"{area}/{f}")
        (out / f"{f}.html").write_text(t, encoding="utf-8")
        left = [w for w in ("Neath", "Port Talbot", "npt-", "Margam", "Pontardawe", "Aberavon", "Wales-wide") if w in t]
        if left:
            raise SystemExit(f"{area}/{f}: Neath wording left: {left}")
    print(f"wrote {out} and {HERE / 'heroes' / area}")


if __name__ == "__main__":
    for a, c in AREAS.items():
        make(a, c)
