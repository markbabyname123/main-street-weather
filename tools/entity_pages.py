#!/usr/bin/env python3
"""Programmatic, pre-rendered pages for Main Street Weather (Dec 12, 2026), run by tools/sitekit.py build on every scheduled run.
Uses only the bundled public-domain lookup files (U.S. Census places/ZIPs, NOAA 1991-2020 normals) to write weather/ (hub, state hubs,
one page per town with a NOAA normals station within 2 miles, plus the featured towns). Forecasts are never baked: each page loads the
live National Weather Service forecast in the browser, like the home page. Also pre-renders the home page's default-town climate table."""
import json, os, re, shutil, html, datetime
E = lambda s: html.escape(str(s), quote=True)
SC = "<" + "/script>"

def slug(s):
    s = str(s).lower().replace("&", " and ").replace("'", "").replace("\u2019", "").replace(".", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

CSS = """<style>:root{--bg:#f6f7f9;--card:#fff;--ink:#16202c;--mut:#5a6676;--line:#dde2ea;--acc:#1f4e8c}@media(prefers-color-scheme:dark){:root{--bg:#10151c;--card:#18202a;--ink:#e9eef4;--mut:#9eabba;--line:#2b3644;--acc:#8fb6ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}header.top,main{max-width:900px;margin:0 auto;padding:16px 18px 0}header.top a{color:var(--ink);font-weight:800;text-decoration:none;font-size:18px}
h1{font-size:clamp(26px,4.5vw,38px);line-height:1.15;margin:14px 0 8px}h2{font-size:20px;margin:26px 0 8px}h3{font-size:16px;margin:16px 0 4px}a{color:var(--acc)}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:14px 0}
.big{font-size:clamp(30px,6vw,44px);font-weight:800;margin:4px 0}.mut{color:var(--mut)}.crumb{font-size:14px;color:var(--mut)}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);font-size:14px}.tw{overflow-x:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}.st{background:var(--bg);border-radius:12px;padding:10px 12px}.st b{display:block;font-size:20px}.links a{display:inline-block;margin:0 12px 6px 0}.btn{display:inline-block;background:var(--acc);color:#fff;text-decoration:none;font-weight:700;border-radius:10px;padding:10px 16px}@media(prefers-color-scheme:dark){.btn{color:#0b1220}}</style>"""

def page(site, title, body, ld, head_extra=""):
    lds = "".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace("</", "<\\/") + SC for x in ld)
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<meta name="color-scheme" content="light dark">\n'
            "<title>" + E(title) + "</title>\n" + CSS + lds + head_extra + '\n</head><body>\n<header class="top"><a href="/">' + E(site) + "</a></header>\n<main>\n" + body + "\n</main>\n</body></html>\n")

def crumbs(base, items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": base + u} for i, (n, u) in enumerate(items)]}
def faqld(faq):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
def faqhtml(faq): return "<h2>Questions</h2>" + "".join("<h3>" + E(q) + "</h3><p>" + E(a) + "</p>" for q, a in faq)
def table(hdr, rows): return '<div class="tw"><table><tr>' + "".join("<th>" + h + "</th>" for h in hdr) + "</tr>" + "".join("<tr>" + "".join("<td>" + c + "</td>" for c in r) + "</tr>" for r in rows) + "</table></div>"

class Out:
    def __init__(self, root): self.root, self.items = root, []
    def write(self, rel, content, desc):
        path = os.path.join(self.root, rel); os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").write(content); self.items.append((rel, desc))

def fill(h, id_, inner):
    pat = re.compile(r'(id="%s"[^>]*>)(?:<!--PR-->.*?<!--/PR-->)?' % id_, re.S)
    if not pat.search(h): raise SystemExit("prerender target missing: " + id_)
    return pat.sub(lambda m0: m0.group(1) + "<!--PR-->" + inner + "<!--/PR-->", h, count=1)

def block(h, anchor, inner):
    """Insert or refresh a static HTML block (<!--SEO:LINKS:START-->...END) just before anchor."""
    a, b = "<!--SEO:LINKS:START-->", "<!--SEO:LINKS:END-->"
    if a in h: i = h.index(a); j = h.index(b) + len(b); return h[:i] + a + inner + b + h[j:]
    if anchor not in h: raise SystemExit("links anchor missing: " + anchor)
    return h.replace(anchor, a + inner + b + "\n" + anchor, 1)


# ---------------- Main Street Weather (NWS forecasts live in the browser; NOAA normals + Census places baked) ----------------
import math, collections
STN = {"AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California","CO":"Colorado","CT":"Connecticut","DE":"Delaware","DC":"District of Columbia","FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois","IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana","ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota","MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada","NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York","NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon","PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota","TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia","WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming","PR":"Puerto Rico"}
MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
MONL = ["January","February","March","April","May","June","July","August","September","October","November","December"]
MAX_MI = 2.0   # a town gets a page when a NOAA normals station is within 2 miles, so its climate figures are genuinely local
FEATURED = [("Marfa","TX"),("Bisbee","AZ"),("Yellow Springs","OH"),("Bar Harbor","ME"),("Taos","NM"),("Deadwood","SD"),("Eureka Springs","AR"),("Port St. Lucie","FL")]
SRC = "Forecasts: National Weather Service (api.weather.gov), loaded live in your browser. Climate averages: NOAA 1991\u20132020 U.S. Climate Normals. Town list and ZIP codes: U.S. Census Bureau. All public domain."

FC_JS = ("<script>(function(){var el=document.getElementById('fc');if(!el||!window.fetch)return;var la=el.getAttribute('data-lat'),lo=el.getAttribute('data-lon');"
  "function j(u){return fetch(u,{headers:{Accept:'application/geo+json'}}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json()})}"
  "function e(s){return String(s).replace(/[&<>\"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]})}"
  "j('https://api.weather.gov/points/'+la+','+lo).then(function(p){return j(p.properties.forecast)}).then(function(f){var ps=f.properties.periods.slice(0,14);"
  "el.innerHTML='<div class=\"tw\"><table><tr><th>When</th><th>Temp</th><th>Forecast</th><th>Rain</th></tr>'+ps.map(function(x){var pr=x.probabilityOfPrecipitation&&x.probabilityOfPrecipitation.value;return '<tr><td><b>'+e(x.name)+'</b></td><td>'+e(x.temperature)+'\u00b0'+e(x.temperatureUnit)+'</td><td>'+e(x.shortForecast)+'</td><td>'+(pr==null?'\u2014':e(pr)+'%')+'</td></tr>'}).join('')+'</table></div><p class=\"mut\" style=\"font-size:13px\">National Weather Service forecast, issued '+e(new Date(f.properties.updateTime||f.properties.updated).toLocaleString())+'.</p>'})"
  ".catch(function(){el.innerHTML='<p>The live forecast could not load right now. <a href=\"https://forecast.weather.gov/MapClick.php?lat='+la+'&lon='+lo+'\">Open it on weather.gov</a>.</p>'})})();" + SC)

def dist(a_lat, a_lon, b_lat, b_lon):
    c = math.cos(math.radians(a_lat)); return math.hypot(b_lat - a_lat, (b_lon - a_lon) * c) * 69.0

def generate(root, cfg):
    base = cfg["site_url"].rstrip("/"); site = cfg["name"]
    G = lambda n: json.load(open(os.path.join(root, "geo", n + ".json"), encoding="utf-8"))
    P, N, Z = G("places"), G("normals"), G("zips")
    ng = collections.defaultdict(list)
    for i, n in enumerate(N): ng[(int(math.floor(n[1])), int(math.floor(n[2])))].append(i)
    def nearest_station(lat, lon):
        best, bd = None, 1e9
        for gx in range(int(math.floor(lat)) - 1, int(math.floor(lat)) + 2):
            for gy in range(int(math.floor(lon)) - 1, int(math.floor(lon)) + 2):
                for i in ng[(gx, gy)]:
                    d = dist(lat, lon, N[i][1], N[i][2])
                    if d < bd: best, bd = i, d
        return best, bd
    feat = set(FEATURED)
    towns = []
    for p in P:
        if p[1] not in STN: continue
        si, d = nearest_station(p[2], p[3])
        if si is None: continue
        if d <= MAX_MI or ((p[0], p[1]) in feat and d <= 30): towns.append((p, si, d))
    zips = collections.defaultdict(list)
    for z in Z: zips[(z[1].lower(), z[2])].append(z[0])
    # stable unique slugs per state
    used = set(); rows = []
    for p, si, d in sorted(towns, key=lambda t: (t[0][1], t[0][0], t[0][2])):
        s = slug(p[0]) or "town"; k = (p[1], s); n = 2
        while k in used: k = (p[1], "%s-%d" % (slug(p[0]), n)); n += 1
        used.add(k); rows.append({"name": p[0], "st": p[1], "lat": p[2], "lon": p[3], "slug": k[1], "stn": N[si], "mi": d})
    bys = collections.defaultdict(list)
    for r in rows: bys[r["st"]].append(r)
    d0 = os.path.join(root, "weather")
    if os.path.isdir(d0): shutil.rmtree(d0)
    out = Out(root)
    srcp = '<p class="mut" style="font-size:13px">' + E(SRC) + "</p>"
    def norms(stn): return [{"hi": stn[3 + m], "lo": stn[15 + m], "p": stn[27 + m], "w": stn[39 + m]} for m in range(12)]
    for st, lst in bys.items():
        sn = STN[st]
        for r in lst:
            n = norms(r["stn"]); nm = r["name"]; full = "%s, %s" % (nm, st)
            hiM = max(range(12), key=lambda m: n[m]["hi"]); loM = min(range(12), key=lambda m: n[m]["lo"]); wetM = max(range(12), key=lambda m: n[m]["p"])
            ann = sum(m["p"] for m in n); wet = sum(m["w"] for m in n)
            far = "under 1 mile" if r["mi"] < 1 else "about %d miles" % round(r["mi"])
            title = "%s Weather: 7-Day Forecast & Climate Averages (NWS, NOAA)" % full
            desc = "%s, %s weather: the live National Weather Service 7-day forecast plus NOAA 1991\u20132020 averages \u2014 %s highs average %.0f\u00b0F, %s lows %.0f\u00b0F, and %.1f inches of precipitation a year." % (nm, sn, MONL[hiM], n[hiM]["hi"], MONL[loM], n[loM]["lo"], ann)
            faq = [("What is the hottest month in %s?" % full, "%s, with an average high of %.0f\u00b0F (NOAA 1991\u20132020 normals, %s station, %s from town)." % (MONL[hiM], n[hiM]["hi"], r["stn"][0].title(), far)),
                   ("How cold does %s get in winter?" % full, "The coldest month is %s, with an average low of %.0f\u00b0F and an average high of %.0f\u00b0F." % (MONL[loM], n[loM]["lo"], n[loM]["hi"])),
                   ("How much rain does %s get?" % full, "About %.1f inches of precipitation a year on average, with %s the wettest month (%.2f in) and about %.0f days a year with at least 0.10 inch." % (ann, MONL[wetM], n[wetM]["p"], wet)),
                   ("Where does the %s forecast come from?" % nm, "The 7-day forecast on this page is loaded live from the National Weather Service for %s's coordinates every time you open it." % nm)]
            zz = sorted(zips.get((nm.lower(), st), []))[:12]
            near = sorted((x for x in lst if x is not r), key=lambda x: dist(r["lat"], r["lon"], x["lat"], x["lon"]))[:8]
            body = ('<p class="crumb"><a href="/weather/">Weather by state</a> \u203a <a href="/weather/%s/">%s</a> \u203a %s</p><h1>%s weather</h1>' % (st.lower(), E(sn), E(nm), E(full)) +
                    '<div class="grid"><div class="st">Avg %s high<b>%.0f\u00b0F</b><span class="mut">warmest month</span></div><div class="st">Avg %s low<b>%.0f\u00b0F</b><span class="mut">coldest month</span></div><div class="st">Precipitation<b>%.1f in/yr</b><span class="mut">wettest: %s</span></div><div class="st">Wet days<b>%.0f / yr</b><span class="mut">0.10 in or more</span></div></div>' % (MON[hiM], n[hiM]["hi"], MON[loM], n[loM]["lo"], ann, MONL[wetM], wet) +
                    '<h2>7-day forecast for %s</h2><div class="card" id="fc" data-lat="%.4f" data-lon="%.4f"><p>Loading the National Weather Service forecast\u2026 <a href="https://forecast.weather.gov/MapClick.php?lat=%.4f&amp;lon=%.4f">Open it on weather.gov</a></p></div>' % (E(nm), r["lat"], r["lon"], r["lat"], r["lon"]) +
                    "<h2>Monthly climate averages (1991\u20132020)</h2>" + table(["Month", "Avg high", "Avg low", "Precip", "Wet days"], [[MONL[m], "%.0f\u00b0F" % n[m]["hi"], "%.0f\u00b0F" % n[m]["lo"], "%.2f in" % n[m]["p"], "%.1f" % n[m]["w"]] for m in range(12)]) +
                    '<p class="mut">NOAA 1991\u20132020 U.S. Climate Normals from the %s station, %s from %s. Wet days are days with at least 0.10 inch of precipitation.</p>' % (E(r["stn"][0].title()), far, E(nm)) +
                    (("<p>ZIP codes: %s</p>" % ", ".join(zz)) if zz else "") +
                    (('<h2>Nearby towns</h2><p class="links">' + " ".join('<a href="/weather/%s/%s/">%s</a>' % (st.lower(), x["slug"], E(x["name"])) for x in near) + "</p>") if near else "") +
                    '<p><a class="btn" href="/">Hourly forecast, weekend outlook and any town or ZIP</a></p>' + faqhtml(faq) + srcp)
            out.write("weather/%s/%s/index.html" % (st.lower(), r["slug"]), page(site, title, body, [faqld(faq), crumbs(base, [("Weather by state", "/weather/"), (sn, "/weather/%s/" % st.lower()), (full, "/weather/%s/%s/" % (st.lower(), r["slug"]))])]) .replace("</body>", FC_JS + "\n</body>"), desc)
        trs = [['<a href="/weather/%s/%s/">%s</a>' % (st.lower(), r["slug"], E(r["name"])), "%.0f\u00b0F" % r["stn"][3 + 6], "%.0f\u00b0F" % r["stn"][15 + 0], "%.1f in" % sum(r["stn"][27:39])] for r in sorted(lst, key=lambda x: x["name"])]
        body = ('<p class="crumb"><a href="/weather/">Weather by state</a> \u203a %s</p><h1>%s weather by town</h1><p>%d %s towns with a NOAA climate station in or next to town. Each page has the live National Weather Service forecast and 30-year monthly averages.</p>' % (E(sn), E(sn), len(lst), E(sn)) +
                table(["Town", "July avg high", "January avg low", "Precip / yr"], trs) + srcp)
        out.write("weather/%s/index.html" % st.lower(), page(site, "%s Weather by Town: Forecasts & Climate Averages for %d Towns" % (sn, len(lst)), body, [crumbs(base, [("Weather by state", "/weather/"), (sn, "/weather/%s/" % st.lower())])]),
                  "Live National Weather Service forecasts and NOAA 1991\u20132020 climate averages for %d towns in %s." % (len(lst), sn))
    sts = sorted(bys, key=lambda s: STN[s])
    body = ("<h1>Small-town weather by state</h1><p>%d towns across %d states with a NOAA climate station in or next to town.</p>" % (len(rows), len(sts)) +
            table(["State", "Towns"], [['<a href="/weather/%s/">%s</a>' % (s.lower(), E(STN[s])), str(len(bys[s]))] for s in sts]) + srcp)
    out.write("weather/index.html", page(site, "Small-Town Weather by State: Forecasts & Climate Averages | Main Street Weather", body, [crumbs(base, [("Weather by state", "/weather/")])]),
              "Live National Weather Service forecasts and NOAA climate averages for %d U.S. small towns, organized by state." % len(rows))
    prerender_home(root, rows, bys, sts, nearest_station, N, norms)
    return out.items

def prerender_home(root, rows, bys, sts, nearest_station, N, norms):
    p = os.path.join(root, "index.html"); h = open(p, encoding="utf-8").read()
    si, d = nearest_station(30.3107, -104.0255); n = norms(N[si])
    h = fill(h, "climateNote", E("NOAA 1991\u20132020 U.S. Climate Normals from the nearest station, %s (%s from Marfa). Wet days are days with at least 0.10 inch of precipitation." % (N[si][0], "under 1 mile" if d < 1 else "about %d miles" % round(d))))
    h = fill(h, "climateTable", "<table><thead><tr><th>Month</th><th>Avg high</th><th>Avg low</th><th>Precip</th><th>Wet days</th></tr></thead><tbody>" + "".join("<tr><td>%s</td><td>%.0f\u00b0</td><td>%.0f\u00b0</td><td>%.2f in</td><td>%.1f</td></tr>" % (MON[m], n[m]["hi"], n[m]["lo"], n[m]["p"], n[m]["w"]) for m in range(12)) + "</tbody></table>")
    h = fill(h, "placeMeta", "Marfa, Texas \u00b7 default town")
    idx = {(r["name"], r["st"]): r for r in rows}
    feat = [idx[k] for k in FEATURED if k in idx]
    links = ('<section class="wrap" aria-label="Weather by state"><h2>Small-town weather by state</h2><p class="section-note">Live NWS forecasts and 30-year NOAA climate averages for %d towns. <a href="/weather/">All states</a></p>' % len(rows) +
             ('<p style="line-height:2"><b>Featured:</b> ' + " \u00b7 ".join('<a href="/weather/%s/%s/">%s, %s</a>' % (r["st"].lower(), r["slug"], E(r["name"]), r["st"]) for r in feat) + "</p>" if feat else "") +
             '<p style="line-height:2">' + " \u00b7 ".join('<a href="/weather/%s/">%s</a>' % (s.lower(), E(STN[s])) for s in sts) + "</p></section>\n")
    h = block(h, "<footer>", links)
    open(p, "w", encoding="utf-8").write(h)
