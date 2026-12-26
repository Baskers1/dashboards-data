"""Embed the social round-up (buzz.json) into the three Neath Port Talbot pages.

usage: python3 -I embed_buzz.py buzz.json in.html out.html

Writes `const BUZZ={...}` plus a panel that renders it. BUZZ is deliberately its
own const and NOT part of DATA: the daily task rebuilds DATA from the scraper
every morning (npt_whatson.py ingest), which would wipe anything stored inside
it, while `apply` only rewrites DATA and leaves the rest of the page verbatim.
So the round-up survives the daily refresh and is replaced only by re-running
this script.

Re-runnable: it strips its own previous injection before adding the new one, so
a page does not accumulate copies. The page type is detected from the markup —
whatson/season get an aside panel, big buttons gets a plainer section.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from npt_whatson import read, write, load_json, to_script_json  # noqa: E402

START, END = "/*BUZZ-START*/", "/*BUZZ-END*/"
ASIDE_ANCHOR = "${panelNotes()}${panelSources()}"
ASIDE_WITH = "${panelBuzz()}" + ASIDE_ANCHOR
BIG_ANCHOR = '$("#main").innerHTML=html;'
BIG_WITH = 'html+=panelBuzz();' + BIG_ANCHOR

# Wide pages (whatson, season). st.towns is a Set of selected towns; an item with
# no towns is area-wide and always shows.
PANEL_WIDE = """
function buzzShown(towns){if(!st.towns||!st.towns.size)return true;if(!towns||!towns.length)return true;return towns.some(t=>st.towns.has(t))}
function buzzLinks(ls){return (ls||[]).map(l=>`<a href="${esc(safeUrl(l.u))}" target="_blank" rel="noopener">${esc(l.t)}</a>`).join(" · ")}
function panelBuzz(){
  if(typeof BUZZ!=="object"||!BUZZ)return"";
  const th=(BUZZ.themes||[]).filter(x=>buzzShown(x.towns));
  const pl=(BUZZ.places||[]).filter(x=>buzzShown(x.town?[x.town]:[]));
  const co=(BUZZ.complaints||[]).filter(x=>buzzShown(x.towns));
  const po=(BUZZ.posts||[]).filter(x=>buzzShown(x.towns));
  if(!th.length&&!pl.length&&!co.length&&!po.length)return"";
  let h=`<section class="panel buzz"><h3>What people are saying <small>${esc(BUZZ.pulled||"")}${BUZZ.pulled?" · updated every Tuesday":""}</small></h3>`;
  if(BUZZ.summary&&(!st.towns||!st.towns.size))h+=`<p class="s buzz-sum">${esc(BUZZ.summary)}</p>`;
  if(th.length)h+=`<ul class="list buzz-th">${th.map(x=>`<li><b>${esc(x.title)}</b><div class="s">${esc(x.text)}</div>${x.links&&x.links.length?`<div class="k">${buzzLinks(x.links)}</div>`:""}</li>`).join("")}</ul>`;
  if(co.length)h+=`<details class="srcd"${st.openBuzz?" open":""}><summary>Grumbles <span class="n">${co.length}</span></summary><ul class="list">${co.map(x=>`<li><b>${esc(x.title)}</b><div class="s">${esc(x.text)}</div></li>`).join("")}</ul></details>`;
  h+=`</section>`;
  if(pl.length)h+=`<section class="panel buzz"><h3>Best-liked places <small>${pl.length}</small></h3><ul class="list">${pl.map(x=>`<li>${x.link?`<a href="${esc(safeUrl(x.link))}" target="_blank" rel="noopener">${esc(x.name)}</a>`:`<b>${esc(x.name)}</b>`} <span class="k">${esc(x.town||"")}</span><div class="s">${esc(x.why||"")}</div></li>`).join("")}</ul></section>`;
  if(po.length)h+=`<section class="panel buzz"><h3>Most-shared posts <small>${po.length}</small></h3><ul class="list">${po.map(x=>`<li><a href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener">${esc(x.title)}</a><div class="k">${esc(x.platform||"")}${x.n?" · "+esc(x.n)+" "+esc(x.unit||""):""}</div></li>`).join("")}</ul></section>`;
  return h;
}
"""

# Big-buttons page. One town at a time (st.town, "All" or a town name), older
# audience: no video round-up, bigger text, no collapsed sections.
PANEL_BIG = """
function buzzShown(towns){if(!st.town||st.town==="All")return true;if(!towns||!towns.length)return true;return towns.indexOf(st.town)>-1}
function panelBuzz(){
  if(typeof BUZZ!=="object"||!BUZZ)return"";
  const th=(BUZZ.themes||[]).filter(x=>buzzShown(x.towns));
  const pl=(BUZZ.places||[]).filter(x=>buzzShown(x.town?[x.town]:[]));
  const co=(BUZZ.complaints||[]).filter(x=>buzzShown(x.towns));
  if(!th.length&&!pl.length&&!co.length)return"";
  let h=`<section class="day buzz"><h2>What people are saying</h2>`+(BUZZ.pulled?`<p>Updated every Tuesday. Last updated ${esc(BUZZ.pulled)}.</p>`:"");
  if(BUZZ.summary&&(!st.town||st.town==="All"))h+=`<p>${esc(BUZZ.summary)}</p>`;
  h+=th.map(x=>`<p><strong>${esc(x.title)}.</strong> ${esc(x.text)}</p>`).join("");
  if(pl.length)h+=`<h2>Places people rate</h2>`+pl.map(x=>`<p><strong>${esc(x.name)}</strong> (${esc(x.town||"")}). ${esc(x.why||"")}</p>`).join("");
  if(co.length)h+=`<h2>Things people grumble about</h2>`+co.map(x=>`<p><strong>${esc(x.title)}.</strong> ${esc(x.text)}</p>`).join("");
  return h+`</section>`;
}
"""

def strip(s):
    """Remove a previous injection, so the script can be run again on its output."""
    while START in s and END in s:
        a = s.index(START)
        b = s.index(END) + len(END)
        if s[b:b + 1] == "\n":  # the newline embed() adds after the block
            b += 1
        s = s[:a] + s[b:]
    return s.replace(ASIDE_WITH, ASIDE_ANCHOR).replace(BIG_WITH, BIG_ANCHOR)


def embed(s, buzz):
    s = strip(s)
    big = BIG_ANCHOR in s and ASIDE_ANCHOR not in s
    block = START + "\nconst BUZZ=" + to_script_json(buzz) + ";\n" + (PANEL_BIG if big else PANEL_WIDE) + END + "\n"
    anchor = "const DATA="
    if anchor not in s:
        raise SystemExit("const DATA= not found: not a built Neath Port Talbot page")
    i = s.index(anchor)
    s = s[:i] + block + s[i:]
    if big:
        s = s.replace(BIG_ANCHOR, BIG_WITH, 1)
    else:
        if ASIDE_ANCHOR not in s:
            raise SystemExit("aside anchor not found: page structure has changed")
        s = s.replace(ASIDE_ANCHOR, ASIDE_WITH)
    return s, big


def main(buzz_path, src, dst):
    buzz = load_json(buzz_path)
    out, big = embed(read(src), buzz)
    write(dst, out)
    kind = "big buttons" if big else "wide"
    print(f"embedded buzz ({kind}): {len(buzz.get('themes') or [])} themes, "
          f"{len(buzz.get('places') or [])} places, {len(buzz.get('complaints') or [])} grumbles, "
          f"{len(buzz.get('posts') or [])} posts -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(0)
    main(*sys.argv[1:4])
