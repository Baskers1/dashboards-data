#!/usr/bin/env python3
"""Keep a dashboard page small: its big data goes in data.json and its photos in img/.

  python3 page_split_join.py split PAGE.html OUTDIR [MIN_BYTES]
      writes OUTDIR/index.html, OUTDIR/data.json and OUTDIR/img/* (photos, if the page has any inline)
  python3 page_split_join.py split --all-scripts PAGE.html OUTDIR [MIN_BYTES]
      for pages whose data sits in several inline scripts (the weather boards): see ALL-SCRIPTS below
  python3 page_split_join.py join  INDEX.html DATA.json PAGE.html
      puts the data back inline: PAGE.html is the old single-file page (photos stay as img/ links)
      (works for both kinds of split page; data.json says which kind it is)

What split does, in the page's main <script> (the largest inline script):
  1. Every line that starts `const NAME=<JSON object or array>;` (also let/var, and an optional
     /*comment*/ before it) is decoded. Any string in it that is an inline photo
     ("data:image/...;base64,...") is saved as img/<sha12>.<ext> and replaced by that path.
  2. Such a line whose JSON is at least MIN_BYTES (default 1024) long becomes
     `const NAME=window.__PD.NAME;` and its value goes in data.json.
  3. Inline photos in CSS, url(data:image/...;base64,...), anywhere in the page, become url(img/...).
  4. The main script becomes <script type="text/plain" id="pd-main"> and a small loader is added
     before </body>: it fetches data.json, sets window.__PD, then runs the main script. If data.json
     cannot be loaded, a red box says so.
join reverses step 2 and 4 exactly. Photos are not put back: the page keeps its img/ links, so
publish the img/ files once and keep them on the artifact.
Same names and paths every time, so split -> join -> split gives the same files.

ALL-SCRIPTS (added 1 Dec 2026, for the weather boards; the default mode above is unchanged):
  - data lines are taken from every plain inline <script>, not only the largest, and a data line
    may also end with "," (as in `var W={...},CYL={...};`: only W moves);
  - every plain inline script from the first one that held moved data to the end of the page is
    kept as <script type="text/plain" data-pd-run ...> (its other attributes, such as id, stay),
    and the loader runs them in their original order once data.json has loaded. Scripts before
    that one still run at once, as before. data.json's _pd says {"v": 2, "mode": "all"}.
"""
import base64, hashlib, json, os, re, sys

MARK = "/* pd-loader */"
LOADER = MARK + """
(function(){
var s=document.getElementById("pd-main");
fetch("data.json",{cache:"no-cache"}).then(function(r){if(!r.ok)throw new Error("data.json returned HTTP "+r.status);return r.json();}).then(function(j){
if(!j||typeof j!=="object"||!j._pd)throw new Error("data.json is not this page's data");
window.__PD=j;var n=document.createElement("script");n.textContent=s.textContent;document.body.appendChild(n);
}).catch(function(e){var b=document.createElement("div");b.setAttribute("role","alert");
b.style.cssText="margin:16px;padding:16px;border:2px solid #b00020;border-radius:8px;background:#fff4f4;color:#000;font-size:16px";
b.textContent="This page could not load its listings ("+e.message+"). Try reloading the page.";document.body.prepend(b);});
})();
"""
OPEN_MAIN = '<script type="text/plain" id="pd-main">'
RUN_ATTR = ' type="text/plain" data-pd-run'
LOADER_ALL = MARK + """
(function(){
var ss=Array.prototype.slice.call(document.querySelectorAll("script[data-pd-run]"));
fetch("data.json",{cache:"no-cache"}).then(function(r){if(!r.ok)throw new Error("data.json returned HTTP "+r.status);return r.json();}).then(function(j){
if(!j||typeof j!=="object"||!j._pd)throw new Error("data.json is not this page's data");
window.__PD=j;ss.forEach(function(s){var n=document.createElement("script");
for(var i=0;i<s.attributes.length;i++){var a=s.attributes[i];if(a.name!=="type"&&a.name!=="data-pd-run")n.setAttribute(a.name,a.value);}
n.textContent=s.textContent;s.parentNode.insertBefore(n,s.nextSibling);});
}).catch(function(e){var b=document.createElement("div");b.setAttribute("role","alert");
b.style.cssText="margin:16px;padding:16px;border:2px solid #b00020;border-radius:8px;background:#fff4f4;color:#000;font-size:16px";
b.textContent="This page could not load its data ("+e.message+"). Try reloading the page.";document.body.prepend(b);});
})();
"""
SCRIPT_TAG = re.compile(r"<script([^>]*)>(.*?)</script>", re.S)
LINE = re.compile(r'^(?P<p>(?:/\*[^\n]*?\*/)?[ \t]*(?:const|let|var)[ \t]+(?P<n>[A-Za-z_$][\w$]*)[ \t]*=[ \t]*)(?=[\[{])', re.M)
CSS_IMG = re.compile(r'url\((["\']?)data:image/([a-z+]+);base64,([A-Za-z0-9+/=\s]+)\1\)')
EXT = {"jpeg": "jpg", "jpg": "jpg", "png": "png", "webp": "webp", "gif": "gif", "svg+xml": "svg"}
DEC = json.JSONDecoder()


def script_json(obj):
    """Same as the builders' to_script_json: no '<' at all, so </script> can never appear."""
    t = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return t.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def main_script(s):
    best = None
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", s, re.S):
        if m.group(1).strip():
            continue
        if best is None or len(m.group(2)) > len(best.group(2)):
            best = m
    if best is None:
        raise SystemExit("no plain inline <script> found (already split? use join first)")
    return best


class Images:
    def __init__(self, outdir):
        self.dir, self.files = os.path.join(outdir, "img"), {}

    def save(self, kind, b64):
        raw = base64.b64decode(re.sub(r"\s+", "", b64), validate=True)
        ext = EXT.get(kind)
        if not ext:
            raise SystemExit(f"unknown image type {kind}")
        name = f"img/{hashlib.sha256(raw).hexdigest()[:12]}.{ext}"
        if name not in self.files:
            os.makedirs(self.dir, exist_ok=True)
            with open(os.path.join(os.path.dirname(self.dir), name), "wb") as f:
                f.write(raw)
            self.files[name] = len(raw)
        return name

    def walk(self, v):
        if isinstance(v, str):
            m = re.match(r"data:image/([a-z+]+);base64,(.*)$", v, re.S)
            return self.save(m.group(1), m.group(2)) if m else v
        if isinstance(v, list):
            return [self.walk(x) for x in v]
        if isinstance(v, dict):
            return {k: self.walk(x) for k, x in v.items()}
        return v


def split(src, outdir, min_bytes=1024):
    s = open(src, encoding="utf-8").read()
    if MARK in s:
        raise SystemExit("page is already split; run join first")
    os.makedirs(outdir, exist_ok=True)
    imgs = Images(outdir)
    m = main_script(s)
    body = m.group(2)
    out, pos, data, prefix = [], 0, {}, {}
    for lm in LINE.finditer(body):
        if lm.start() < pos:
            continue
        name = lm.group("n")
        try:
            val, end = DEC.raw_decode(body, lm.end())
        except ValueError:
            continue
        rest = re.match(r"[ \t]*;", body[end:])
        if not rest:
            continue
        end += rest.end()
        val = imgs.walk(val)
        txt = script_json(val)
        if name in data:
            raise SystemExit(f"two data lines named {name}")
        out.append(body[pos:lm.start()])
        if len(txt.encode()) >= min_bytes:
            data[name], prefix[name] = val, lm.group("p")
            out.append(lm.group("p") + "window.__PD." + name + ";")
        else:
            out.append(lm.group("p") + txt + ";")
        pos = end
    out.append(body[pos:])
    if not data:
        raise SystemExit("nothing big enough to move out")
    new_body = "".join(out)
    page = s[:m.start()] + OPEN_MAIN + new_body + "</script>" + s[m.end():]
    page = CSS_IMG.sub(lambda c: "url(" + imgs.save(c.group(2), c.group(3)) + ")", page)
    tag = "<script>\n" + LOADER + "</script>\n"
    i = page.rfind("</body>")
    page = page[:i] + tag + page[i:] if i >= 0 else page + tag
    if "data:image/" in page:
        print("note: some inline images remain (not in a data line or CSS url())", file=sys.stderr)
    doc = {"_pd": {"v": 1, "prefix": prefix}}
    doc.update(data)
    with open(os.path.join(outdir, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(outdir, "data.json"), "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(json.dumps(k) + ":" + script_json(v) for k, v in doc.items()) + "\n}\n")
    # prove it reverses
    back = join_text(page, json.load(open(os.path.join(outdir, "data.json"), encoding="utf-8")))
    for k in data:
        v, _ = DEC.raw_decode(back, back.index(prefix[k], back.index("<script>")) + len(prefix[k]))
        assert v == data[k], k
    kb = lambda n: f"{n / 1024:.0f} KB"
    print(f"{outdir}/index.html {kb(len(page.encode()))}; data.json {kb(os.path.getsize(os.path.join(outdir, 'data.json')))} "
          f"({', '.join(data)}); img/ {len(imgs.files)} files {kb(sum(imgs.files.values()))}")


def _move_lines(body, imgs, data, prefix, sep, min_bytes):
    """ALL-SCRIPTS: move this script's data lines out; same rules as split(), plus "," endings."""
    out, pos = [], 0
    for lm in LINE.finditer(body):
        if lm.start() < pos:
            continue
        name = lm.group("n")
        try:
            val, end = DEC.raw_decode(body, lm.end())
        except ValueError:
            continue
        rest = re.match(r"[ \t]*([;,])", body[end:])
        if not rest:
            continue
        end += rest.end()
        val = imgs.walk(val)
        txt = script_json(val)
        out.append(body[pos:lm.start()])
        if len(txt.encode()) >= min_bytes:
            if name in data:
                raise SystemExit(f"two data lines named {name}")
            data[name], prefix[name], sep[name] = val, lm.group("p"), rest.group(1)
            out.append(lm.group("p") + "window.__PD." + name + rest.group(1))
        else:
            out.append(lm.group("p") + txt + rest.group(1))
        pos = end
    out.append(body[pos:])
    return "".join(out)


def split_all(src, outdir, min_bytes=1024):
    s = open(src, encoding="utf-8").read()
    if MARK in s:
        raise SystemExit("page is already split; run join first")
    if RUN_ATTR in s:
        raise SystemExit("page already contains data-pd-run scripts")
    os.makedirs(outdir, exist_ok=True)
    imgs = Images(outdir)
    data, prefix, sep = {}, {}, {}
    out, pos, deferring = [], 0, False
    for m in SCRIPT_TAG.finditer(s):
        attrs = m.group(1)
        names = re.findall(r'([a-zA-Z-]+)\s*=', attrs)
        if "src" in names or "type" in names:
            continue
        before = len(data)
        body = _move_lines(m.group(2), imgs, data, prefix, sep, min_bytes)
        if len(data) > before:
            deferring = True
        opener = "<script" + (RUN_ATTR if deferring else "") + attrs + ">"
        out.append(s[pos:m.start()] + opener + body + "</script>")
        pos = m.end()
    out.append(s[pos:])
    if not data:
        raise SystemExit("nothing big enough to move out")
    page = "".join(out)
    page = CSS_IMG.sub(lambda c: "url(" + imgs.save(c.group(2), c.group(3)) + ")", page)
    tag = "<script>\n" + LOADER_ALL + "</script>\n"
    i = page.rfind("</body>")
    page = page[:i] + tag + page[i:] if i >= 0 else page + tag
    doc = {"_pd": {"v": 2, "mode": "all", "prefix": prefix, "sep": sep}}
    doc.update(data)
    with open(os.path.join(outdir, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(outdir, "data.json"), "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(json.dumps(k) + ":" + script_json(v) for k, v in doc.items()) + "\n}\n")
    # prove it reverses: joining gives the page with every data line inline again
    back = join_text(page, json.load(open(os.path.join(outdir, "data.json"), encoding="utf-8")))
    if MARK in back or RUN_ATTR in back or "window.__PD." in back:
        raise SystemExit("join did not restore the page")
    for k in data:
        v, _ = DEC.raw_decode(back, back.index(prefix[k] + script_json(data[k])) + len(prefix[k]))
        assert v == data[k], k
    kb = lambda n: f"{n / 1024:.0f} KB"
    print(f"{outdir}/index.html {kb(len(page.encode()))}; data.json {kb(os.path.getsize(os.path.join(outdir, 'data.json')))} "
          f"({', '.join(data)}); img/ {len(imgs.files)} files {kb(sum(imgs.files.values()))}")


def join_text(page, doc):
    meta = doc.get("_pd") or {}
    if meta.get("mode") == "all":
        if MARK not in page:
            raise SystemExit("page is not a split page")
        a = page.index("<script>\n" + MARK)
        b = page.index("</script>\n", a) + len("</script>\n")
        page = page[:a] + page[b:]
        page = page.replace("<script" + RUN_ATTR, "<script")
        for name, p in meta.get("prefix", {}).items():
            sp = meta.get("sep", {}).get(name, ";")
            ref = p + "window.__PD." + name + sp
            if page.count(ref) != 1:
                raise SystemExit(f"{name}: expected one '{ref}' in the page, found {page.count(ref)}")
            page = page.replace(ref, p + script_json(doc[name]) + sp, 1)
        return page
    if MARK not in page or OPEN_MAIN not in page:
        raise SystemExit("page is not a split page")
    a = page.index("<script>\n" + MARK)
    b = page.index("</script>\n", a) + len("</script>\n")
    page = page[:a] + page[b:]
    page = page.replace(OPEN_MAIN, "<script>", 1)
    for name, p in meta.get("prefix", {}).items():
        ref = p + "window.__PD." + name + ";"
        if page.count(ref) != 1:
            raise SystemExit(f"{name}: expected one '{ref}' in the page, found {page.count(ref)}")
        page = page.replace(ref, p + script_json(doc[name]) + ";", 1)
    return page


def join(index, datafile, out):
    page = open(index, encoding="utf-8").read()
    doc = json.load(open(datafile, encoding="utf-8"))
    res = join_text(page, doc)
    with open(out, "w", encoding="utf-8") as f:
        f.write(res)
    print(f"{out} {len(res.encode()) / 1024:.0f} KB (data back inline: {', '.join(doc['_pd']['prefix'])})")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:2] == ["split", "--all-scripts"] and len(a) in (4, 5):
        split_all(a[2], a[3], int(a[4]) if len(a) == 5 else 1024)
    elif a[:1] == ["split"] and len(a) in (3, 4):
        split(a[1], a[2], int(a[3]) if len(a) == 4 else 1024)
    elif a[:1] == ["join"] and len(a) == 4:
        join(a[1], a[2], a[3])
    else:
        raise SystemExit(__doc__)
