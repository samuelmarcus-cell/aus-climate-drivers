"""
Build the static dashboard page from the pipeline's JSON outputs.

    python site/build_site.py dashboard_data _site

Reads the JSON files written by pipeline/drivers_pipeline.py from the first
folder and writes _site/index.html (plus the font files and a copy of the data
under _site/data/). Every chart is drawn here as inline SVG or an HTML grid,
so the page needs no JavaScript. Standard library only.

Layout, top to bottom:
  1. Summary sentence and Fig. 1, every driver as a row of monthly anomaly
     colours on one shared time axis (a Hovmöller-style strip chart).
  2. A table of this week's values with the agencies' thresholds.
  3. Detail figures with real axes (Figs 2-8).
  4. Australian rainfall and temperature by region, in the same strip grammar.
  5. History: past seasonal rainfall under the same driver combinations.
  6. Official outlooks, methods and known gaps.
"""
import sys, os, json, shutil, math, html, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schematics
import impacts as IM

DATA = sys.argv[1] if len(sys.argv) > 1 else "dashboard_data"
OUT = sys.argv[2] if len(sys.argv) > 2 else "_site"
HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(OUT, "data"), exist_ok=True)

# Colour: one diverging ramp for anomalies (ColorBrewer RdBu), and the brown-green
# ramp (BrBG) for rainfall, the convention Australian rainfall maps use.
RDBU = ["#253073", "#4B94BA", "#F1ECEB", "#C66B4D", "#630E23"]   # cmocean "balance", as on the maps
BRBG = ["#6F3F06", "#DFC27D", "#F5F5F5", "#80CDC1", "#01665E"]
INK, INK2, RULE, GRID = "#14171A", "#50565E", "#D5D8DC", "#E7E9EC"
WARM_T, COOL_T = "#9A2E1C", "#1F4E8C"        # warm and cool, dark enough for text


def load(name):
    with open(os.path.join(DATA, f"{name}.json")) as f:
        return json.load(f)["rows"]


def esc(s):
    return html.escape(str(s))


def fmt_signed(v, nd=2):
    if v is None:
        return "—"
    s = f"{abs(v):.{nd}f}"
    return ("+" if v > 0 else "−" if v < 0 else "") + s


def nice_date(iso):
    return dt.date.fromisoformat(iso[:10]).strftime("%-d %b %Y")


def month_name(iso, fmt="%B %Y"):
    return dt.date.fromisoformat(iso[:10]).strftime(fmt)


def ramp(v, scale, stops=RDBU):
    """Fill colour for an anomaly v on a ramp saturating at +/-scale, plus a readable text colour."""
    if v is None:
        return "#F1F2F4", INK2
    t = max(-1.0, min(1.0, v / scale))
    x = (t + 1) * 2                           # 0..4 along the five stops
    i = min(3, int(x))
    f = x - i
    a, b = stops[i], stops[i + 1]
    rgb = [round(int(a[k:k + 2], 16) * (1 - f) + int(b[k:k + 2], 16) * f) for k in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(rgb), text_on(rgb)


def text_on(rgb):
    """White or ink, whichever contrasts more with the fill (WCAG relative luminance)."""
    lin = [((c / 255) / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4) for c in rgb]
    lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    ink_lum = 0.0081                                  # luminance of #14171A
    return "#FFFFFF" if 1.05 / (lum + 0.05) > (lum + 0.05) / (ink_lum + 0.05) else INK


def hover_zone(x, y, w, h, tips, mode):
    """An invisible rectangle holding every value as JSON; the tooltip script maps the pointer's x to an index.
    mode 'point': values sit at the left and right edges and evenly between; 'slot': each value fills a slot."""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" class="hz" data-mode="{mode}" '
            f"data-tips='{esc(json.dumps(tips, ensure_ascii=False))}'/>")


def lat_label_txt(v):
    return f"{abs(v):.1f}°{'S' if v < 0 else 'N'}"


def sign_text(v):
    """Text colour for a signed state: dark red for positive, dark blue for negative."""
    return WARM_T if v and v > 0 else COOL_T if v and v < 0 else INK


# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
status_rows = load("status")
status = {r["index"]: r for r in status_rows}
by_driver = {}
for r in status_rows:
    by_driver.setdefault(r["driver"], []).append(r)
relw = load("rnino34_weekly")          # weekly relative and traditional Niño 3.4 (OISST, computed)
roni = load("roni")                    # NOAA's official ENSO index since Feb 2026
peaks = load("enso_peaks")
dmi_w = load("dmi_weekly")
dmi_m = load("dmi_monthly")
rn34_m = load("rnino34_monthly")
soi_m = load("soi")
sam = load("sam_monthly")
mjo = load("mjo_daily")
comp = {r["key"]: r for r in load("rain_composites")}
classes = {r["driver"]: r["class"] for r in load("current_classes")}
seas = load("seas_monthly")


def load_opt(name):
    p = os.path.join(DATA, name)
    return json.load(open(p)) if os.path.exists(p) else {}


maps = load_opt("maps.json")
RR = load_opt("rain_recent.json")      # recent Australian rainfall (pipeline/rain_recent.py)

# Every figure and table row names its source with a link (all checked to resolve).
CPC = "https://www.cpc.ncep.noaa.gov"
SRC = {
    "oisst": ("NOAA OISST v2.1", "https://psl.noaa.gov/data/gridded/data.noaa.oisst.v2.highres.html"),
    "ersst": ("NOAA ERSSTv6", "https://psl.noaa.gov/data/gridded/data.noaa.ersst.v6.html"),
    "roni": ("NOAA CPC RONI", f"{CPC}/products/analysis_monitoring/enso/roni/"),
    "rn34": ("NOAA CPC relative Niño 3.4", f"{CPC}/data/indices/Rnino34.ascii.txt"),
    "wksst": ("NOAA CPC weekly Niño indices", f"{CPC}/data/indices/wksst9120.for"),
    "soi": ("NOAA CPC SOI", f"{CPC}/data/indices/soi"),
    "bomsoi": ("Bureau of Meteorology SOI", "https://www.bom.gov.au/climate/enso/soi/"),
    "aao": ("NOAA CPC AAO (SAM) index", f"{CPC}/products/precip/CWlink/daily_ao_index/aao/aao.shtml"),
    "romi": ("NOAA PSL ROMI", "https://psl.noaa.gov/mjo/mjoindex/"),
    "gpcp": ("NOAA GPCP v2.3", "https://psl.noaa.gov/data/gridded/data.gpcp.html"),
    "agcd": ("Bureau of Meteorology AGCD v1.0.3 via NCI", "https://thredds.nci.org.au/thredds/catalog/zv2/agcd/v1-0-3/catalog.html"),
    "ozone": ("NASA Ozone Watch", "https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html"),
    "cpcstrat": ("NOAA CPC polar stratosphere", f"{CPC}/products/stratosphere/polar/polar.shtml"),
    "nmme": ("NOAA CPC NMME", f"{CPC}/products/NMME/current/plume.html"),
    "ecmwf": ("ECMWF open charts (© ECMWF, CC BY 4.0)", "https://charts.ecmwf.int/products/seasonal_system5_nino_plumes"),
    "cpcprob": ("NOAA CPC ENSO probabilities", f"{CPC}/products/analysis_monitoring/enso/roni/probabilities/"),
    "cpcstr": ("NOAA CPC strength probabilities", f"{CPC}/products/analysis_monitoring/enso/roni/strengths/"),
    "bomenso": ("Bureau of Meteorology", "https://www.bom.gov.au/climate/enso/"),
    "c3s": ("Copernicus Climate Change Service seasonal charts (ECMWF SEAS5)", "https://climate.copernicus.eu/charts/packages/c3s_seasonal/products/c3s_seasonal_plume_ecmf?area=iod&type=plume"),
    "silo": ("SILO (Queensland Government), from Bureau of Meteorology observations, CC BY 4.0", "https://www.longpaddock.qld.gov.au/silo/gridded-data/"),
    "cpcmjo": ("NOAA CPC MJO monitoring", f"{CPC}/products/precip/CWlink/MJO/mjo.shtml"),
}


def SRC_(*keys, note=""):
    links = ", ".join(f'<a href="{SRC[k][1]}">{SRC[k][0]}</a>' for k in keys)
    return f'<span class="src">Source: {links}{note}.</span>'
outl = load_opt("outlooks.json")

n34 = status["Relative Niño 3.4, weekly"]
trad = status["Traditional Niño 3.4, weekly"]
dmiw = status["DMI weekly"]
samr = status["SAM / AAO, monthly mean"]
mjor = by_driver["MJO"][0]
roni_now = roni[-1]
cur_peak = next((p for p in peaks if p["current"]), None)
top = peaks[0] if peaks else None

# ---------------------------------------------------------------------------
# Words that depend on the numbers (strength by RONI, the official index)
# ---------------------------------------------------------------------------
enso = classes["ENSO"]
rv = roni_now["roni"]
if enso == "El Niño" or rv >= 0.5:
    strength = "very strong" if rv >= 2.0 else "strong" if rv >= 1.5 else "moderate" if rv >= 1.0 else "weak"
    head = f"A {strength} El Niño"
elif enso == "La Niña" or rv <= -0.5:
    strength = "strong" if rv <= -1.5 else "moderate" if rv <= -1.0 else "weak"
    head = f"A {strength} La Niña"
else:
    head = "ENSO neutral"
if cur_peak and cur_peak["rank"] == 1:
    record_txt = " That is the strongest El Niño on NOAA's relative index since 1950."
elif cur_peak and top:
    record_txt = (f" So far that ranks {['', 'first', 'second', 'third', 'fourth', 'fifth'][min(cur_peak['rank'], 5)] if cur_peak['rank'] <= 5 else 'below the top five'}"
                  f" since 1950 on that index, behind {top['event']} ({fmt_signed(top['peak_roni'])} °C); the top peaks sit within a few tenths"
                  f" of each other, and NOAA can revise recent values.")
    _djf = next((r for r in outl.get("enso_strengths", {}).get("rows", []) if r["season"] == "DJF"), None)
    if _djf:
        record_txt += f" NOAA CPC gives a {_djf['p'][-1]}% chance that December–February RONI reaches +2.0 °C or more."
else:
    record_txt = ""
iod = classes["IOD"]
same_way = (enso == "El Niño" and iod == "Positive IOD") or (enso == "La Niña" and iod == "Negative IOD")
if iod == "Neutral":
    head += ", with a neutral Indian Ocean."
elif same_way:
    head += ", with the Indian Ocean leaning the same way."
else:
    head += f", with a {iod.lower().replace('iod', 'IOD')}."

lede = (f"The relative Niño 3.4 index, which both the Bureau of Meteorology and NOAA now use, is {fmt_signed(n34['value'], 2)} °C "
        f"in NOAA's daily OISST data (week ending {nice_date(n34['as_of'])}), and NOAA's three-month RONI is {fmt_signed(rv)} °C ({roni_now['season']} {roni_now['year']})."
        + record_txt
        + f" The Indian Ocean Dipole index is {fmt_signed(dmiw['value'])} °C, and the Southern Annular Mode averaged {fmt_signed(samr['value'])} in "
        + month_name(samr["as_of"], "%B") + "."
        + (" IOD events usually decay quickly once the monsoon arrives, around the end of spring (Bureau of Meteorology)."
           if iod != "Neutral" and dt.date.fromisoformat(dmiw["as_of"]).month in (11, 12, 1, 2) else ""))

has_bomsoi = bool((outl.get("bom_soi") or {}).get("rows"))

# Freshness check. Each value has an as_of date; if a source stops updating, flag it instead of
# showing an old number as if it were current. Limits are generous: about twice each source's usual lag.
BUILT = dt.datetime.now(dt.timezone.utc).date()
STALE = []                                     # (what, last value's date) for the banner at the top


def age_days(as_of):
    return (BUILT - dt.date.fromisoformat(as_of[:10])).days


def stale_limit(r):
    """Days after which a value counts as out of date."""
    if "RONI" in r["index"]:
        return 110        # three-month mean dated by its middle month; out about six weeks later, updated monthly
    if r["as_of"][8:10] == "15":
        return 65         # monthly mean dated mid-month; normally out within three weeks of the month's end
    return 14             # daily or weekly series


# ---------------------------------------------------------------------------
# Fig. 1: every driver on one monthly time axis (last 36 months)
# ---------------------------------------------------------------------------
def series(rows, key, date="date"):
    return {r[date][:7]: r[key] for r in rows if r.get(key) is not None}


MATRIX = [   # group, label, {YYYY-MM: value}, decimals, unit
    ("ENSO", "Relative Niño 3.4", series(rn34_m, "rnino34"), 2, "°C"),
    ("ENSO", "SOI", series(soi_m, "soi"), 1, "std"),
    ("Indian Ocean", "Dipole Mode Index", series(dmi_m, "dmi"), 2, "°C"),
    ("Indian Ocean", "SE Indian Ocean SST", series(seas, "seind"), 2, "°C"),
    ("Indian Ocean", "NW Australian seas SST", series(seas, "nwaus"), 2, "°C"),
    ("Extratropics", "Southern Annular Mode", series(sam, "sam"), 2, "std"),
    ("Extratropics", "Tasman Sea SST", series(seas, "tasman"), 2, "°C"),
    ("Extratropics", "Coral Sea SST", series(seas, "coral"), 2, "°C"),
    ("Tropics", "Tropical-mean SST", series(seas, "tropics"), 2, "°C"),
]
last_month = max(max(s) for _, _, s, _, _ in MATRIX)
y, m = int(last_month[:4]), int(last_month[5:])
MONTHS = []
for _ in range(36):
    MONTHS.append(f"{y:04d}-{m:02d}")
    m -= 1
    if m == 0:
        y, m = y - 1, 12
MONTHS.reverse()


def sd(vals):
    mu = sum(vals) / len(vals)
    return math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals))




# All drivers together: one small chart per index, each in its own units, on one shared monthly axis.
# Positive anomalies fill warm, negative cool; dashed lines mark the Bureau's event thresholds where they exist.
ROW_INFO = {"Relative Niño 3.4": ("rn34", "ENSO", 0.8), "SOI": ("soi", "ENSO; negative = El Niño-like", None),
            "Dipole Mode Index": ("ersst", "IOD", 0.4), "SE Indian Ocean SST": ("ersst", None, None),
            "NW Australian seas SST": ("ersst", None, None), "Southern Annular Mode": ("aao", "SAM", None),
            "Tasman Sea SST": ("ersst", None, None), "Coral Sea SST": ("ersst", None, None),
            "Tropical-mean SST": ("ersst", "20°S–20°N", None)}
UNIT_LIM = {}                                   # one scale per unit, so rows in the same units compare directly
for _g, _l, _ser, _nd, _u in MATRIX:
    _v = [abs(_ser[mo]) for mo in MONTHS if _ser.get(mo) is not None]
    UNIT_LIM[_u] = max(UNIT_LIM.get(_u, 0), max(_v + [ROW_INFO.get(_l, (0, 0, 0))[2] or 0]))
UNIT_LIM = {u: math.ceil(v * 2) / 2 for u, v in UNIT_LIM.items()}   # round up to the next 0.5
stack = ['<div class="stk">']
for group, label, ser, nd, unit in MATRIX:
    src_k, sub, thr = ROW_INFO.get(label, ("ersst", None, None))
    vals = [ser.get(mo) for mo in MONTHS]
    got = [v for v in vals if v is not None]
    lim = UNIT_LIM[unit]
    W, H = 720, 60
    X = lambda k: (k + 0.5) / len(MONTHS) * W
    Y = lambda v: H / 2 - v / lim * (H / 2 - 2)
    sv = [f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" class="stk-svg" aria-hidden="true">']
    for k, mo in enumerate(MONTHS):
        if mo.endswith("-01"):
            sv.append(f'<line x1="{k / len(MONTHS) * W:.1f}" x2="{k / len(MONTHS) * W:.1f}" y1="0" y2="{H}" class="jan"/>')
    if thr:
        for t in (thr, -thr):
            sv.append(f'<line x1="0" x2="{W}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="thr"/>')
    for k, v in enumerate(vals):
        if v is None:
            continue
        y0, y1 = sorted((Y(0), Y(v)))
        sv.append(f'<rect x="{X(k) - W / len(MONTHS) * .42:.1f}" y="{y0:.1f}" width="{W / len(MONTHS) * .84:.1f}" height="{max(y1 - y0, .6):.1f}" '
                  f'fill="{RDBU[4] if v > 0 else RDBU[0]}"/>')
    sv.append(f'<line x1="0" x2="{W}" y1="{Y(0):.1f}" y2="{Y(0):.1f}" class="z"/>')
    sv.append(hover_zone(0, 0, W, H, [f"{label}, {month_name(mo + '-15', '%b %Y')}: " + (f"{fmt_signed(v, nd)} {unit}" if v is not None else "no data")
                                        for mo, v in zip(MONTHS, vals)], "slot"))
    sv.append("</svg>")
    lm = max(ser)
    lv = ser[lm]
    stack.append(f'<div class="stk-row"><div class="stk-l"><b>{esc(label)}</b><span>{esc(unit)}, scale ±{UNIT_LIM[unit]:g}{" · " + esc(sub) if sub else ""}'
                 f'{f" · dashed ±{thr}" if thr else ""}</span></div>{"".join(sv)}'
                 f'<div class="stk-v"><b style="color:{sign_text(lv)}">{fmt_signed(lv, nd)}</b><span>{month_name(lm + "-15", "%b %Y")}</span></div></div>')
stack.append('<div class="stk-row stk-ax"><div></div><div class="stk-years">'
             + "".join(f'<span style="left:{k / len(MONTHS) * 100:.2f}%">{mo[:4]}</span>' for k, mo in enumerate(MONTHS) if mo.endswith("-01"))
             + '</div><div></div></div></div>')


# ---------------------------------------------------------------------------
# Detail charts: plain SVG line/bar charts with axes
# ---------------------------------------------------------------------------
def chart(W, H, ylo, yhi, yticks, xlabels, layers, band=None, label="", ylab="", right_axis=False, tips=None):
    """layers: list of ('line'|'area'|'bars', values, options). xlabels: (fraction 0-1, text)."""
    L, R, T, B = 40, (34 if right_axis else 8), 24, 22
    pw, ph = W - L - R, H - T - B
    Y = lambda v: T + (yhi - v) / (yhi - ylo) * ph
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}" class="ch">']
    if band:
        out.append(f'<rect x="{L}" y="{Y(band):.1f}" width="{pw}" height="{Y(-band) - Y(band):.1f}" class="band"/>')
    for t in yticks:
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"zero" if t == 0 else "gl"}"/>'
                   f'<text x="{L - 5}" y="{Y(t) + 3.5:.1f}" class="yt">{fmt_signed(t, 1 if any(abs(x) % 1 for x in yticks) else 0)}</text>'
                   + (f'<text x="{W - R + 5}" y="{Y(t) + 3.5:.1f}" class="yt" text-anchor="start" style="text-anchor:start">{fmt_signed(t, 1 if any(abs(x) % 1 for x in yticks) else 0)}</text>' if right_axis else ""))
    for f, txt in xlabels:
        x = L + f * pw
        anchor = "start" if f < 0.02 else "end" if f > 0.98 else "middle"
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T + ph}" y2="{T + ph + 3}" class="tk"/>'
                   f'<text x="{x:.1f}" y="{H - 5}" text-anchor="{anchor}" class="xt">{esc(txt)}</text>')
    for kind, vals, o in layers:
        n = len(vals)
        X = lambda i: L + (i / max(1, n - 1)) * pw
        if kind == "line":
            pts = [(X(i), Y(v)) for i, v in enumerate(vals) if v is not None]
            d = " ".join(("M" if k == 0 else "L") + f"{x:.1f} {y:.1f}" for k, (x, y) in enumerate(pts))
            out.append(f'<path d="{d}" fill="none" stroke="{o.get("stroke", INK)}" stroke-width="{o.get("w", 1.6)}" '
                       f'{"stroke-dasharray=" + chr(34) + o["dash"] + chr(34) if o.get("dash") else ""} stroke-linejoin="round"/>')
        elif kind == "area":       # positive part warm, negative part cool
            z = Y(0)
            for sign, col in ((1, RDBU[4]), (-1, RDBU[0])):
                pts = " ".join(f"L{X(i):.2f} {Y(max(v, 0) if sign > 0 else min(v, 0)):.1f}" for i, v in enumerate(vals))
                out.append(f'<path d="M{L} {z:.1f} {pts} L{W - R} {z:.1f} Z" fill="{col}"/>')
        elif kind == "bars":
            bw = pw / n
            for i, v in enumerate(vals):
                if v is None:
                    continue
                y0, y1 = sorted((Y(0), Y(v)))
                out.append(f'<rect x="{L + i * bw + bw * 0.12:.1f}" y="{y0:.1f}" width="{bw * 0.76:.1f}" height="{max(y1 - y0, .5):.1f}" pointer-events="none" '
                           f'fill="{RDBU[4] if v > 0 else RDBU[0]}"/>')
    if tips:                                   # one hover zone over the plot; the page's script picks the nearest value
        bars = any(k == "bars" for k, _, _ in layers)          # bar charts centre each value in its own slot
        out.append(hover_zone(L, T, pw, ph, tips, "slot" if bars else "point"))
    if ylab:
        out.append(f'<text x="{L - 5}" y="14" class="yl">{esc(ylab)}</text>'
                   + (f'<text x="{W - R + 5}" y="14" class="yl" style="text-anchor:start">{esc(ylab)}</text>' if right_axis else ""))
    out.append("</svg>")
    return "".join(out)


def x_dates(dates, every_months=None, fmt="%b", years=None):
    """Axis labels at the given iso dates: either at each January of years divisible by `years`, or every n months."""
    n = len(dates)
    labs = []
    for i, d in enumerate(dates):
        dd = dt.date.fromisoformat(d[:10])
        if years and dd.month == 1 and dd.year % years == 0 and (i == 0 or dt.date.fromisoformat(dates[i - 1][:10]).year != dd.year):
            labs.append((i / (n - 1), str(dd.year)))
        if every_months and (i == 0 or dt.date.fromisoformat(dates[i - 1][:10]).month != dd.month) and dd.month % every_months == 1 % every_months:
            labs.append((i / (n - 1), dd.strftime(fmt)))
    return labs


# Fig. 2: weekly relative vs traditional Niño 3.4
wk = [r["rnino34"] for r in relw]
wk_t = [r["nino34"] for r in relw]
hi2 = math.ceil(max(wk + wk_t) + 0.3)
lo2 = min(-1, math.floor(min(wk + wk_t) - 0.2))
fig_enso = chart(780, 240, lo2, hi2, list(range(lo2, hi2 + 1)), x_dates([r["date"] for r in relw], every_months=2, fmt="%b %y"),
                 [("line", wk_t, {"stroke": INK2, "w": 1.2, "dash": "3 3"}), ("line", wk, {"stroke": RDBU[4], "w": 2})],
                 band=0.8, label="Weekly relative and traditional Niño 3.4, last 52 weeks", ylab="°C", right_axis=True,
                 tips=[f"Week ending {nice_date(r['date'])}: relative {fmt_signed(r['rnino34'])} °C, traditional {fmt_signed(r['nino34'])} °C" for r in relw])
# Fig. 3: weekly DMI
dv = [r["dmi"] for r in dmi_w]
lim3 = max(1.0, math.ceil(max(abs(v) for v in dv) * 2 + 0.5) / 2)
fig_dmi = chart(780, 240, -lim3, lim3, [k / 2 for k in range(int(-lim3 * 2), int(lim3 * 2) + 1)],
                x_dates([r["date"] for r in dmi_w], every_months=2, fmt="%b %y"),
                [("line", dv, {"stroke": INK, "w": 1.8})], band=0.4, label="Weekly Dipole Mode Index, last 52 weeks", ylab="°C", right_axis=True,
                tips=[f"Week ending {nice_date(r['date'])}: DMI {fmt_signed(r['dmi'])} °C" for r in dmi_w])
# Fig. 5: RONI since 1950
rr = [r["roni"] for r in roni]
fig_roni = chart(780, 200, -2.5, 3, [-2, -1, 0, 1, 2, 3],
                 [(i / (len(roni) - 1), str(r["year"])) for i, r in enumerate(roni) if r["season"] == "DJF" and r["year"] % 10 == 0],
                 [("area", rr, {})], band=0.5, label="Relative Oceanic Niño Index since 1950", ylab="°C", right_axis=True,
                 tips=[f"{r['season']} {r['year']}: RONI {fmt_signed(r['roni'])} °C" for r in roni])


# ENSO outlook: the RONI record for the last 12 seasons, then CPC's official strength probabilities.
# Each forecast season is a column; each strength category is a band over its range of RONI values,
# shaded by its probability (darker = more likely). Nothing is interpolated between categories.
def enso_outlook_chart():
    st = outl.get("enso_strengths")
    if not st:
        return ""
    hist = roni[-12:]
    fc = st["rows"]
    bounds = [(-9, -2.0), (-2.0, -1.5), (-1.5, -1.0), (-1.0, -0.5), (-0.5, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 9)]
    W, H, L, Rm, T, B = 780, 250, 34, 6, 30, 34
    ylo, yhi = -1.5, 3.0
    n = len(hist) + len(fc)
    pw, ph = W - L - Rm, H - T - B
    hw = pw * 0.45 / len(hist)                     # observed seasons: narrower columns
    cw = pw * 0.55 / len(fc)                       # forecast seasons: wider, to hold the numbers
    Y = lambda v: T + (yhi - max(ylo, min(yhi, v))) / (yhi - ylo) * ph
    X = lambda i: L + (i + 0.5) * hw if i < len(hist) else L + len(hist) * hw + (i - len(hist) + 0.5) * cw
    o = [f'<svg viewBox="0 0 {W} {H}" role="img" class="ch" aria-label="RONI over the last {len(hist)} seasons and NOAA CPC strength probabilities for the next {len(fc)}">']
    o.append(f'<rect x="{L}" y="{Y(0.5):.1f}" width="{pw}" height="{Y(-0.5) - Y(0.5):.1f}" class="band"/>')
    for t in [-1, 0, 1, 2, 3]:
        o.append(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"zero" if t == 0 else "gl"}"/>'
                 f'<text x="{L - 5}" y="{Y(t) + 3.5:.1f}" class="yt">{fmt_signed(t, 0)}</text>')
    x0 = L + len(hist) * hw
    o.append(f'<rect x="{x0:.1f}" y="{T}" width="{pw - len(hist) * hw:.1f}" height="{ph}" fill="#F7F8F9"/>')
    for j, r in enumerate(fc):
        for (a, b), pr in zip(bounds, r["p"]):
            if pr <= 0:
                continue
            y0, y1 = Y(min(b, yhi)), Y(max(a, ylo))
            col = RDBU[4] if a >= 0.5 else RDBU[0] if b <= -0.5 else "#8E959D"
            o.append(f'<rect x="{x0 + j * cw + 1:.1f}" y="{y0:.1f}" width="{cw - 2:.1f}" height="{y1 - y0:.1f}" fill="{col}" '
                     f'fill-opacity="{0.08 + 0.92 * pr / 100:.2f}" data-tip="{esc(r["season"])} (outlook issued {esc(st["issued"] or "")}): {pr}% chance RONI {esc(st["categories"][bounds.index((a, b))])} °C"/>')
            if pr >= 15:
                o.append(f'<text x="{x0 + (j + .5) * cw:.1f}" y="{(y0 + y1) / 2 + 3.5:.1f}" text-anchor="middle" class="pv" '
                         f'fill="{"#fff" if pr >= 55 else INK}">{pr}</text>')
    hv = [r["roni"] for r in hist]
    d = " ".join(("M" if i == 0 else "L") + f"{X(i):.1f} {Y(v):.1f}" for i, v in enumerate(hv))
    o.append(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="2"/>')
    o.append(f'<circle cx="{X(len(hv) - 1):.1f}" cy="{Y(hv[-1]):.1f}" r="3" fill="{INK}"/>')
    for i, r in enumerate(hist):
        o.append(f'<rect x="{L + i * hw:.1f}" y="{T}" width="{hw:.1f}" height="{ph}" class="hit" data-tip="{esc(r["season"])} {r["year"]}: RONI {fmt_signed(r["roni"])} °C (observed)"/>')
    o.append(f'<line x1="{x0:.1f}" x2="{x0:.1f}" y1="{T}" y2="{T + ph}" stroke="{INK}" stroke-width="1"/>')
    o.append(f'<text x="{x0 + 4:.1f}" y="{T - 8}" class="xt" style="font-weight:600">NOAA CPC outlook, issued {esc(st["issued"] or "")}</text>')
    o.append(f'<text x="{x0 - 4:.1f}" y="{T - 8}" class="xt" text-anchor="end">Observed RONI</text>')
    labs = [r["season"] for r in hist] + [r["season"] for r in fc]
    for i, lab in enumerate(labs):
        if i >= len(hist) or i % 2 == (len(hist) - 1) % 2:
            o.append(f'<text x="{X(i):.1f}" y="{H - 18}" text-anchor="middle" class="xt">{esc(lab)}</text>')
    yrs = [r["year"] for r in hist]
    o.append(f'<text x="{X(0):.1f}" y="{H - 5}" class="xt">{yrs[0]}</text><text x="{X(len(hist) - 1):.1f}" y="{H - 5}" text-anchor="middle" class="xt">{yrs[-1]}</text>')
    o.append(f'<text x="{L - 5}" y="{T - 8}" class="yl">°C</text></svg>')
    return "".join(o)




# Polar vortex strength: daily zonal-mean wind at 60S, 10 hPa this year against the 1979-onward percentiles
def vortex_chart():
    v = outl.get("vortex_u60_10")
    if not v:
        return "", ""
    rows = v["rows"]
    seen = [r["date"] for r in rows if r["u"] is not None and not r.get("fcst")]
    if seen and age_days(seen[-1]) > 14:
        STALE.append(("Polar vortex wind (NASA Ozone Watch)", seen[-1]))
    W, H, L, Rm, T, B = 780, 240, 40, 36, 20, 22
    vals = [x for r in rows for x in (r["min"], r["max"]) + ((r["u"],) if r["u"] is not None else ())]
    ylo, yhi = math.floor(min(vals) / 20) * 20, math.ceil(max(vals) / 20) * 20
    n = len(rows)
    X = lambda i: L + i / (n - 1) * (W - L - Rm)
    Y = lambda u: T + (yhi - u) / (yhi - ylo) * (H - T - B)
    band = lambda a, b: ("M" + " L".join(f"{X(i):.1f} {Y(r[a]):.1f}" for i, r in enumerate(rows))
                         + " L" + " L".join(f"{X(i):.1f} {Y(r[b]):.1f}" for i, r in reversed(list(enumerate(rows)))) + " Z")
    o = [f'<svg viewBox="0 0 {W} {H}" role="img" class="ch" aria-label="Zonal-mean wind at 60 degrees south, 10 hPa, this year against the historical range">']
    for t in range(ylo, yhi + 1, 20):
        o.append(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"zero" if t == 0 else "gl"}"/>'
                 f'<text x="{L - 5}" y="{Y(t) + 3.5:.1f}" class="yt">{t}</text>'
                 f'<text x="{W - Rm + 5}" y="{Y(t) + 3.5:.1f}" class="yt" style="text-anchor:start">{t}</text>')
    o.append(f'<path d="{band("min", "max")}" fill="#F1F2F4"/><path d="{band("p10", "p90")}" fill="#E1E4E8"/>'
             f'<path d="{band("p30", "p70")}" fill="#C9CED4"/>')
    o.append('<path d="' + "M" + " L".join(f"{X(i):.1f} {Y(r['mean']):.1f}" for i, r in enumerate(rows)) + f'" fill="none" stroke="{INK2}" stroke-width="1" stroke-dasharray="3 3"/>')
    for i, r in enumerate(rows):
        d = dt.date.fromisoformat(r["date"])
        if d.day == 1:
            o.append(f'<line x1="{X(i):.1f}" x2="{X(i):.1f}" y1="{H - B}" y2="{H - B + 3}" class="tk"/>'
                     f'<text x="{X(i) + 2:.1f}" y="{H - 6}" class="xt">{d:%b}</text>')
    obs = [(i, r["u"]) for i, r in enumerate(rows) if r["u"] is not None and not r["fcst"]]
    fc = [(i, r["u"]) for i, r in enumerate(rows) if r["u"] is not None and r["fcst"]]
    if obs:
        o.append('<path d="' + "M" + " L".join(f"{X(i):.1f} {Y(u):.1f}" for i, u in obs) + f'" fill="none" stroke="{COOL_T}" stroke-width="2"/>')
        o.append(f'<circle cx="{X(obs[-1][0]):.1f}" cy="{Y(obs[-1][1]):.1f}" r="3" fill="{COOL_T}"/>')
    if fc:
        pts = ([obs[-1]] if obs else []) + fc
        o.append('<path d="' + "M" + " L".join(f"{X(i):.1f} {Y(u):.1f}" for i, u in pts) + f'" fill="none" stroke="{COOL_T}" stroke-width="1.6" stroke-dasharray="4 3"/>')
    jul = next((i for i, r in enumerate(rows) if r["date"][5:] == "07-01"), n // 2)
    o.append(f'<text x="{X(jul):.1f}" y="{Y(0) - 5:.1f}" class="xt">westerly above 0, easterly below</text>')
    vt = []
    for i, r in enumerate(rows):
        t = (f"{nice_date(r['date'])}: " + (f"{fmt_signed(r['u'], 1)} m/s" + (" (forecast)" if r["fcst"] else "") if r["u"] is not None else "no data")
             + f"; mean {fmt_signed(r['mean'], 1)}, 10th–90th percentile {fmt_signed(r['p10'], 1)} to {fmt_signed(r['p90'], 1)} m/s")
        vt.append(t)
    o.append(hover_zone(L, T, W - L - Rm, H - T - B, vt, "point"))
    o.append(f'<text x="{L - 5}" y="9" class="yl">m/s</text></svg>')
    last = rows[obs[-1][0]] if obs else None
    txt = (f"Latest analysis {nice_date(last['date'])}: {fmt_signed(last['u'], 1)} m/s against a {dt.date.fromisoformat(last['date']):%-d %B} mean of {fmt_signed(last['mean'], 1)} m/s"
           + (" (easterly: the final warming has reached 10 hPa" + (", which is usual by this date" if last["mean"] < 0 else "") + ")" if last["u"] < 0 else "") + "." if last else "")
    return "".join(o), txt


fig_vortex, vortex_txt = vortex_chart()

fig_outlook = enso_outlook_chart()
probs = outl.get("enso_probs", {})
prob_line = ""
if probs.get("rows"):
    el = [r for r in probs["rows"] if r["el_nino"] >= 50]
    last_el = el[-1]["season"] if el else None
    prob_line = (f"El Niño chance stays at or above 50% through {last_el}; " if last_el else "") + \
        ", ".join(f'{r["season"]} {r["el_nino"]}%' for r in probs["rows"])

peak_list = "; ".join(f"{p['event']} {fmt_signed(p['peak_roni'])}" + " (so far)" * bool(p["current"]) for p in peaks[:5])
# Fig. 6: SAM, last 36 months
s36 = sam[-36:]
fig_sam = chart(380, 190, -3, 3, [-3, -2, -1, 0, 1, 2, 3], x_dates([r["date"] for r in s36], every_months=6, fmt="%b %y"),
                [("bars", [r["sam"] for r in s36], {})], label="Monthly Southern Annular Mode, last 36 months", ylab="std",
                tips=[f"{month_name(r['date'])}: SAM {fmt_signed(r['sam'])}" for r in s36])

# Fig. 8: SST anomalies around Australia, latest month, as labelled horizontal bars
sea_rows = [r for r in by_driver["Seas"]]
lim8 = max(1.5, math.ceil(max(abs(r["value"]) for r in sea_rows) * 2) / 2)
bars8 = ['<svg viewBox="0 0 380 190" role="img" aria-label="Sea surface temperature anomalies, latest month" class="ch">']
cx, half = 226, 140
for t in [k / 2 for k in range(int(-lim8 * 2), int(lim8 * 2) + 1)]:
    x = cx + t / lim8 * half
    bars8.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="6" y2="166" class="{"zero" if t == 0 else "gl"}"/>'
                 f'<text x="{x:.1f}" y="184" text-anchor="middle" class="xt">{fmt_signed(t, 1) if t else "0"}</text>')
for k, r in enumerate(sea_rows):
    yy = 14 + k * 31
    w = r["value"] / lim8 * half
    name = r["index"].replace(" SST", "").replace(" (20°S–20°N)", "")
    bars8.append(f'<text x="0" y="{yy + 12}" class="bl">{esc(name)}</text>'
                 f'<rect x="0" y="{yy - 6}" width="380" height="28" class="hit" data-tip="{esc(r["index"])}, {esc(month_name(r["as_of"]))}: {fmt_signed(r["value"])} °C"/>'
                 f'<rect x="{min(cx, cx + w):.1f}" y="{yy}" width="{abs(w):.1f}" height="16" fill="{RDBU[4] if r["value"] > 0 else RDBU[0]}" pointer-events="none"/>'
                 f'<text x="{cx + w + (4 if w >= 0 else -4):.1f}" y="{yy + 12}" text-anchor="{"start" if w >= 0 else "end"}" class="bv">{fmt_signed(r["value"])}</text>')
bars8.append("</svg>")
fig_sst = "".join(bars8)

# Fig. 4: MJO phase diagram (RMM convention; SVG y points down, so flip the y component)
track = [(r["rmm1"], -r["rmm2"]) for r in mjo[-40:]]
Rr = max(2.5, math.ceil(2 * (max(max(abs(a), abs(b)) for a, b in track) + 0.3)) / 2)
phase_pos = [(1, -0.86, 0.42), (2, -0.42, 0.88), (3, 0.42, 0.88), (4, 0.86, 0.42), (5, 0.86, -0.36), (6, 0.42, -0.82), (7, -0.42, -0.82), (8, -0.86, -0.36)]
segs = []
for i in range(1, len(track)):
    (a, b), (c, d) = track[i - 1], track[i]
    segs.append(f'<line x1="{a:.3f}" y1="{b:.3f}" x2="{c:.3f}" y2="{d:.3f}" stroke="{INK}" stroke-opacity="{0.18 + 0.82 * i / (len(track) - 1):.2f}" '
                f'stroke-width=".05" stroke-linecap="round"/>')
fig_mjo = (f'<svg viewBox="{-Rr - .55} {-Rr - .55} {2 * Rr + 1.1} {2 * Rr + 1.1}" role="img" class="ch mjo" '
           f'aria-label="MJO phase diagram of the last 40 days, now in phase {mjo[-1]["phase"]}, amplitude {mjo[-1]["amp"]:.2f}">'
           f'<rect x="{-Rr}" y="{-Rr}" width="{2 * Rr}" height="{2 * Rr}" fill="none" stroke="{RULE}" stroke-width=".02"/>'
           + "".join(f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="{GRID}" stroke-width=".02"/>'
                     for a, b, c, d in [(-Rr, 0, Rr, 0), (0, -Rr, 0, Rr), (-Rr, -Rr, Rr, Rr), (-Rr, Rr, Rr, -Rr)])
           + f'<circle cx="0" cy="0" r="1" fill="#F4F5F6" stroke="{RULE}" stroke-width=".025"/>'
           + f'<text x="0" y=".06" font-size=".17" fill="{INK2}" text-anchor="middle">weak</text>'
           + "".join(segs)
           + f'<circle cx="{track[0][0]:.3f}" cy="{track[0][1]:.3f}" r=".09" fill="#fff" stroke="{INK2}" stroke-width=".03"/>'
           + f'<circle cx="{track[-1][0]:.3f}" cy="{track[-1][1]:.3f}" r=".15" fill="{RDBU[4]}"/>'
           + "".join(f'<circle cx="{a:.3f}" cy="{b:.3f}" r=".16" class="hit" data-tip="{esc(nice_date(r["date"]))}: phase {r["phase"]}, amplitude {r["amp"]:.2f}"/>'
                     for (a, b), r in zip(track, mjo[-40:]))
           + "".join(f'<text x="{x * Rr:.2f}" y="{y * Rr:.2f}" font-size=".26" font-weight="600" fill="{INK2}" text-anchor="middle" dominant-baseline="middle">{p}</text>' for p, x, y in phase_pos)
           + f'<text x="0" y="{Rr + .38:.2f}" font-size=".2" fill="{INK2}" text-anchor="middle">Indian Ocean</text>'
           + f'<text x="0" y="{-Rr - .18:.2f}" font-size=".2" fill="{INK2}" text-anchor="middle">Western Pacific</text>'
           + f'<text x="{Rr + .2:.2f}" y="0" font-size=".2" fill="{INK2}" text-anchor="middle" transform="rotate(90 {Rr + .2:.2f} 0)">Maritime Continent</text>'
           + f'<text x="{-Rr - .2:.2f}" y="0" font-size=".2" fill="{INK2}" text-anchor="middle" transform="rotate(-90 {-Rr - .2:.2f} 0)">W. Hemisphere, Africa</text>'
           + "</svg>")

# ---------------------------------------------------------------------------
# This week's table
# ---------------------------------------------------------------------------
# The Bureau's own monthly SOI (Troup), when the FTP read worked; BoM's El Niño / La Niña guide is about -7 / +7
_bs = outl.get("bom_soi", {}).get("rows", [])
if _bs:
    _l, _p = _bs[-1], (_bs[-4] if len(_bs) >= 4 else None)
    by_driver["ENSO"].append({"driver": "ENSO", "index": "SOI (Bureau, Troup)", "as_of": _l["date"], "value": _l["soi"],
                              "units": "Troup", "state": "El Niño-like" if _l["soi"] <= -7 else "La Niña-like" if _l["soi"] >= 7 else "Neutral",
                              "change": round(_l["soi"] - _p["soi"], 1) if _p else None, "change_period": "3 months",
                              "note": "Bureau of Meteorology monthly SOI; sustained values below −7 indicate El Niño"})

GROUP_NAME = {"ENSO": "ENSO", "IOD": "Indian Ocean Dipole", "SAM": "Southern Annular Mode", "MJO": "Madden–Julian Oscillation",
              "Seas": "Seas around Australia"}
def row_src(r):
    i = r["index"]
    if r["driver"] == "MJO":
        k = ["romi"]
    elif i.startswith("RONI"):
        k = ["roni"]
    elif i.startswith("Traditional"):
        k = ["wksst"]
    elif "Bureau" in i:
        k = ["bomsoi"]
    elif i.startswith("SOI"):
        k = ["soi"]
    elif i.startswith("SAM"):
        k = ["aao"]
    elif "weekly" in i:
        k = ["oisst"]
    else:
        k = ["ersst"]
    computed = not any(x in k for x in ("roni", "wksst", "bomsoi", "soi", "aao", "romi"))
    return ", ".join(f'<a href="{SRC[x][1]}">{SRC[x][0].replace("NOAA ", "")}</a>' for x in k) + (" (computed here)" if computed else "")


def short_thr(r):
    """The threshold that names a row's state, in a few characters; the full note is its tooltip."""
    ix = r["index"]
    if ix.startswith("Relative Niño"):
        return "±0.8 °C (Bureau)"
    if ix.startswith("RONI"):
        return "±0.5 °C (NOAA)"
    if ix.startswith("Traditional"):
        return "comparison only"
    if ix.startswith("SOI (Bureau"):
        return "±7 (Bureau)"
    if ix.startswith("SOI"):
        return "±1 std (this page)"
    if ix.startswith("DMI"):
        return "±0.4 °C (Bureau)"
    if ix.startswith("SAM"):
        return "±1 (Bureau)"
    if ix.startswith("MJO"):
        return "amplitude ≥ 1 active"
    return "±0.25 °C near normal"


trows = []
for drv, rows in by_driver.items():
    for k, r in enumerate(rows):
        dec = 1 if ("lat" in r["units"] or "SOI" in r["index"]) else 2
        val_txt = f'{r["value"]:.2f}' if r["driver"] == "MJO" else fmt_signed(r["value"], dec)
        unit = r["units"].replace(" anomaly", "")
        chg = f'{fmt_signed(r["change"], dec)} <span class="per">/ {esc(r["change_period"])}</span>' if r.get("change") is not None else "—"
        st = r["state"]
        state_col = (WARM_T if any(w in st for w in ("El Niño", "Positive", "Warmer", "warm", "Above positive")) else
                     COOL_T if any(w in st for w in ("La Niña", "Negative", "Cooler", "cool", "Below negative")) else INK)
        old = age_days(r["as_of"]) > stale_limit(r)
        if old:
            STALE.append((r["index"], r["as_of"]))
        trows.append(
            f'<tr{" class=gstart" if k == 0 else ""}>'
            + (f'<th scope="rowgroup" rowspan="{len(rows)}">{esc(GROUP_NAME.get(drv, drv))}</th>' if k == 0 else "")
            + f'<td class="ix">{esc(r["index"])}</td>'
            f'<td class="num"><b>{val_txt}</b></td>'
            f'<td class="u">{esc(unit)}</td>'
            f'<td class="d">{esc(r["index"][6:-1] if r["index"].startswith("RONI (") else nice_date(r["as_of"]) if r["as_of"][8:10] != "15" else month_name(r["as_of"], "%b %Y"))}'
            + (f'<span class="stale">{age_days(r["as_of"])} days old: source not updated</span>' if old else "") + '</td>'
            f'<td class="st" style="color:{state_col}">{esc(r["state"])}</td>'
            f'<td class="num chg">{chg}</td>'
            + (f'<td class="nt" data-tip="{esc(r.get("note"))}">{esc(short_thr(r))} <span class="i">i</span></td>' if r.get("note")
               else f'<td class="nt">{"as above" if drv == "Seas" and k > 0 else esc(short_thr(r))}</td>')
            + f'<td class="sc">{row_src(r)}</td></tr>')
stale_html = ("" if not STALE else
              '<p class="stalebox"><b>Some values are out of date.</b> These sources have not published a new value recently, '
              'so the page shows the latest one available: '
              + "; ".join(f"{esc(w)} (last value {esc(w[6:-1] if w.startswith('RONI (') else month_name(d, '%b %Y') if d[8:10] == '15' else nice_date(d))})" for w, d in STALE) + ".</p>")
table_html = ('<table class="tw"><thead><tr><th scope="col">Driver</th><th scope="col">Index</th><th scope="col" class="num">Value</th>'
              '<th scope="col">Unit</th><th scope="col">For</th><th scope="col">State</th><th scope="col" class="num">Change</th>'
              '<th scope="col">Threshold</th><th scope="col">Source</th></tr></thead><tbody>' + "".join(trows) + "</tbody></table>")


# ---------------------------------------------------------------------------
# History tables
# ---------------------------------------------------------------------------
def hist_table(region, season, other, other_classes):
    h = [f'<table class="ht"><thead><tr><th></th>' + "".join(f'<th scope="col">{esc(c)}</th>' for c in other_classes) + "</tr></thead><tbody>"]
    for e in ["El Niño", "Neutral", "La Niña"]:
        h.append(f'<tr><th scope="row">{e}</th>')
        for o in other_classes:
            r = comp.get(f"{region}|{season}|{other}|{e}|{o}")
            v = r["anom_pct"] if r and r["n"] else None
            small = bool(r) and 0 < r["n"] < 5
            bg, fg = ramp(v if not small else (v or 0) * 0.45, 60, BRBG)
            if small:
                fg = INK
            now = e == classes["ENSO"] and o == classes[other]
            h.append(f'<td class="{"now" if now else ""}" style="background:{bg};color:{fg}" data-tip="{esc(("Years: " + r["years"]) if r and r.get("years") else "No years")}">'
                     f'<b>{fmt_signed(v, 0) + "%" if v is not None else "—"}{"†" if small else ""}</b>'
                     f'<small>n = {r["n"] if r else 0}</small></td>')
        h.append("</tr>")
    h.append("</tbody></table>")
    return "".join(h)


def hist_sentence(region, season, other, label):
    r = comp.get(f"{region}|{season}|{other}|{classes['ENSO']}|{classes[other]}")
    if not r or not r["n"]:
        return f"No past {label} had today's combination of {classes['ENSO']} and {classes[other]}."
    word = "below" if r["anom_pct"] < 0 else "above"
    combo = f"{classes['ENSO']} and a {classes[other].lower().replace('iod', 'IOD').replace('sam', 'SAM')}"
    if r["n"] < 5:
        return (f"Only {r['n']} past {label} had {combo}, too few to rely on: they averaged {abs(r['anom_pct']):.0f}% {word} "
                f"the 1991–2020 average ({r['years']}).")
    return f"{label[0].upper() + label[1:]} with {combo} averaged {abs(r['anom_pct']):.0f}% {word} the 1991–2020 average across {r['n']} years."


PAPERS = {   # every paper cited in the text; DOIs checked against Crossref
    "risbey": ("Risbey et al. 2009", "https://doi.org/10.1175/2009MWR2861.1"),
    "ummenhofer": ("Ummenhofer et al. 2009", "https://doi.org/10.1029/2008GL036801"),
    "cai": ("Cai et al. 2011", "https://doi.org/10.1175/2011JCLI4129.1"),
    "hendon": ("Hendon et al. 2007", "https://doi.org/10.1175/JCLI4134.1"),
    "lheureux": ("L'Heureux and Thompson 2006", "https://doi.org/10.1175/JCLI3617.1"),
    "wheeler": ("Wheeler et al. 2009", "https://doi.org/10.1175/2008JCLI2595.1"),
    "lim19": ("Lim et al. 2019", "https://doi.org/10.1038/s41561-019-0456-x"),
    "thompson05": ("Thompson et al. 2005", "https://doi.org/10.1175/JAS-3321.1"),
    "lim25": ("Lim et al. 2025", "https://doi.org/10.1029/2025JD045089"),
    "solomon": ("Solomon 1999", "https://doi.org/10.1029/1999RG900008"),
    "polvani": ("Polvani and Waugh 2004", "https://doi.org/10.1175/1520-0442(2004)017%3C3548:UWAFAA%3E2.0.CO;2"),
}


def cite(k):
    return f'<a href="{PAPERS[k][1]}">{PAPERS[k][0]}</a>'


SEASON_WORD = {"SON": "springs", "DJF": "summers", "JJA": "winters", "MAM": "autumns", "OND": "October–December seasons"}
REGION_WORD = {"Australia": "Australia as a whole", "Northern Australia": "northern Australia", "Southern Australia": "southern Australia",
               "Southeastern Australia": "south-eastern Australia", "Southwestern Australia": "south-western Australia", "Tasmania": "Tasmania"}


def ev(region, season, pair, a, b, what):
    """One evidence sentence from the Bureau's AGCD composites (1950-2024), with its sample size."""
    r = comp.get(f"{region}|{season}|{pair}|{a}|{b}")
    if not r or not r["n"] or r["anom_pct"] is None:
        return ""
    if r["n"] < 5:                                  # too few years to say anything
        return ""
    word = "below" if r["anom_pct"] < 0 else "above"
    return (f"{what[0].upper() + what[1:]} {SEASON_WORD[season]} averaged {abs(r['anom_pct']):.0f}% {word} the 1991–2020 average in {REGION_WORD[region]} "
            f"({r['n']} {SEASON_WORD[season]}, {r['first']}–{r['last']}; {r['above_median_pct']:.0f}% of them above the 1991–2020 median). ")


HX_REG = [("Australia", "Australia"), ("Northern Australia", "North"), ("Southern Australia", "South"),
          ("Southeastern Australia", "South-east"), ("Southwestern Australia", "South-west"), ("Tasmania", "Tasmania")]
HX_ROWS = {"SON": [("ENSO", "El Niño"), ("ENSO", "La Niña"), ("IOD", "Positive IOD"), ("IOD", "Negative IOD"),
                   ("SAM", "Positive SAM"), ("SAM", "Negative SAM")],
           "DJF": [("ENSO", "El Niño"), ("ENSO", "La Niña"), ("SAM", "Positive SAM"), ("SAM", "Negative SAM")]}
HX_ROWS["OND"] = HX_ROWS["SON"]


def hx_key(region, season, drv, state):
    if drv == "ENSO":
        return f"{region}|{season}|{'IOD' if season in ('JJA', 'SON', 'OND') else 'SAM'}|{state}|Any"
    return f"{region}|{season}|{drv}|Any|{state}"


_sam3 = sum(r["sam"] for r in sam[-3:]) / 3
NOW_TIP = {
    "ENSO": f"Latest season's RONI {fmt_signed(roni[-1]['roni'])} °C ({roni[-1]['season']} {roni[-1]['year']}), against ±0.8 °C",
    "IOD": f"Latest month's DMI {fmt_signed(status['DMI monthly']['value'])} °C ({month_name(status['DMI monthly']['as_of'], '%b %Y')}), against ±0.4 °C",
    "SAM": (f"Mean of the last three months {fmt_signed(_sam3)}, against ±0.5 for seasons. "
            f"The latest month ({fmt_signed(samr['value'])}) is within the ±1 monthly threshold, so the table calls it neutral"),
}


def hist_heat(season):
    """Rainfall response: rows are driver states, columns regions; each cell the mean % departure from the
    1991-2020 average, its number of seasons (n) and, on hover, the years and share above the median."""
    h = ['<div class="scrollx"><table class="ht hx"><thead><tr><th></th>' + "".join(f'<th scope="col">{esc(lab)}</th>' for _, lab in HX_REG) + "</tr></thead><tbody>"]
    for drv, st in HX_ROWS[season]:
        now = classes.get(drv) == st
        h.append(f'<tr class="{"now-row" if now else ""}"><th scope="row">{esc(st)}'
                 + (f' <span class="nowtag" data-tip="{esc(NOW_TIP[drv])}">now</span>' if now else "") + "</th>")
        for reg, _ in HX_REG:
            r = comp.get(hx_key(reg, season, drv, st))
            v = r["anom_pct"] if r and r["n"] else None
            small = bool(r) and 0 < r["n"] < 5
            bg, fg = ramp(v if not small else (v or 0) * 0.45, 60, BRBG)
            if small:
                fg = INK
            tip = (f"{st}, {SEASON_WORD[season]}, {reg}: {fmt_signed(v, 0)}% from {r['n']} seasons ({r['years']}); "
                   f"{r['above_median_pct']:.0f}% of them above the 1991–2020 median") if v is not None else "No seasons"
            h.append(f'<td style="background:{bg};color:{fg}" data-tip="{esc(tip)}"><b>{fmt_signed(v, 0) + "%" if v is not None else "—"}'
                     f'{"†" if small else ""}</b><small>n = {r["n"] if r else 0}</small></td>')
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


# History panels, one per season. Figure numbers are shared across the panels, since only one shows.
HSEAS = [("OND", "Oct–Dec", "October–December", "1950–2024"),
         ("DJF", "Summer", "December–February", "1950–51 to 2023–24"),
         ("SON", "Spring", "September–November", "1950–2024")]


def hist_panels():
    fh, fa, fb = F(), F(), F()
    tabs = "".join(f'<button type="button" role="tab" data-season="{k}" aria-selected="{str(i == 0).lower()}">{esc(lab)}</button>'
                   for i, (k, lab, _, _) in enumerate(HSEAS))
    out = [f'<div class="seg" role="tablist" aria-label="Season">{tabs}</div>']
    for i, (k, lab, months, period) in enumerate(HSEAS):
        if k == "DJF":
            a = ("Australia", "SAM", SAM_C, "ENSO and SAM")
            b = ("Southeastern Australia", "SAM", SAM_C, "ENSO and SAM")
        else:
            a = ("Southeastern Australia", "IOD", IOD_C, "ENSO and IOD")
            b = ("Australia", "SAM", SAM_C, "ENSO and SAM")
        src_b = SRC_("agcd", "roni", "aao", note=": rainfall from AGCD")
        src_a = SRC_("agcd", "roni", "aao" if a[1] == "SAM" else "ersst", note=": rainfall from AGCD")
        combo = ""
        for (fig, (reg, oth, cls_, words), src) in [(fa, a, src_a), (fb, b, src_b)]:
            combo += (f'<figure><h3>{esc(REGION_WORD[reg][0].upper() + REGION_WORD[reg][1:])}: {words}</h3>'
                      f'<p class="ht-lead">{esc(hist_sentence(reg, k, oth, SEASON_WORD[k]))}</p>{hist_table(reg, k, oth, cls_)}'
                      f'<figcaption><b>{fig}</b> {months} rainfall by {words} state.'
                      f' <a class="mlink" href="#m-history">Method</a> {src}</figcaption></figure>')
        out.append(
            f'<div class="hpanel" data-season="{k}" role="tabpanel">'
            f'<figure><h3>{months} rainfall by driver state</h3><div class="scrollx">{hist_heat(k)}</div>'
            f'<figcaption><b>{fh}</b> Mean {months} rainfall by driver state and region, {period}.'
            f' <a class="mlink" href="#m-history">Method</a> {SRC_("agcd", "roni", "ersst", "aao", note=": rainfall from AGCD")}</figcaption></figure>'
            f'<h3 class="hx-sub">Two drivers together</h3><div class="two">{combo}</div></div>')
    return "".join(out)


IOD_C = ["Positive IOD", "Neutral", "Negative IOD"]
SAM_C = ["Positive SAM", "Neutral", "Negative SAM"]

# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
CSS = """
@font-face{font-family:"Public Sans";src:url(fonts/public-sans-latin-400-normal.woff2) format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"Public Sans";src:url(fonts/public-sans-latin-500-normal.woff2) format("woff2");font-weight:500;font-display:swap}
@font-face{font-family:"Public Sans";src:url(fonts/public-sans-latin-600-normal.woff2) format("woff2");font-weight:600;font-display:swap}
@font-face{font-family:"Public Sans";src:url(fonts/public-sans-latin-700-normal.woff2) format("woff2");font-weight:700;font-display:swap}
:root{--mxlab:17rem;--ink:#14171A;--ink2:#50565E;--rule:#D5D8DC;--grid:#E7E9EC;--wash:#F4F5F6;--warm:#A3202D;--cool:#1C5494;--lab:13.5rem;--pad:clamp(1rem,3vw,2.5rem)}
*{box-sizing:border-box}
html{scroll-padding-top:4.25rem;scrollbar-color:#B9BEC4 transparent}
body{margin:0;background:#fff;color:var(--ink);font:400 14px/1.5 "Public Sans",system-ui,sans-serif;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
::selection{background:#F4A582;color:var(--ink)}
a{color:inherit;text-decoration:underline;text-decoration-color:#AEB3B9;text-underline-offset:.18em;text-decoration-thickness:1px}
a:hover{text-decoration-color:var(--ink)}
a:focus-visible,summary:focus-visible{outline:2px solid var(--cool);outline-offset:2px;border-radius:1px}
h1,h2,h3{margin:0;font-weight:600;letter-spacing:-.011em}
p{margin:0}
.bar{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.96);border-bottom:1px solid var(--rule)}
.bar-in{max-width:1320px;margin:0 auto;padding:0 var(--pad);height:2.75rem;display:flex;align-items:center;gap:1.5rem}
.bar .home{font-weight:600;color:var(--ink);text-decoration:none;white-space:nowrap}
.bar .home::before{content:"";display:inline-block;width:.55rem;height:.55rem;margin-right:.5rem;background:var(--ink);vertical-align:.05em}
.bar .home:hover{text-decoration:underline}
.bar .when{color:var(--ink2)}
.bar nav{margin-left:auto;display:flex;gap:1.1rem;white-space:nowrap}
.bar-in>b,.bar .when{white-space:nowrap}
.bar nav a{text-decoration:none;color:var(--ink2)}
.bar nav a:hover{color:var(--ink)}
main{max-width:1320px;margin:0 auto;padding:0 var(--pad)}
section{padding:4.5rem 0 4rem;border-top:2px solid var(--ink)}
section:first-child{border-top:0;padding-top:2rem}
.sh{display:grid;grid-template-columns:1fr;gap:.5rem;margin-bottom:1.75rem}
.sh h2{font-size:1.625rem;line-height:1.2;letter-spacing:-.01em}
span.num{display:inline-block;min-width:2.1em;font-variant-numeric:tabular-nums;color:var(--ink2);font-weight:500;letter-spacing:0}
.sh h2 .num{font-size:.875rem;vertical-align:.4em;min-width:2.2rem}
.contents{margin-top:2.5rem;border-top:1px solid var(--rule);padding-top:1rem}
.contents .c-h{font-size:.75rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2);margin-bottom:.5rem}
.contents ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 2rem}
.contents li{border-bottom:1px solid var(--rule);padding:.625rem 0}
.contents li>a{display:grid;grid-template-columns:2rem 1fr;text-decoration:none;color:var(--ink)}
.contents li>a .num{grid-row:1/3;font-size:.8125rem;padding-top:.1rem}
.contents li>a b{font-weight:600;font-size:.9375rem}
.contents li>a span:last-child{font-size:.75rem;color:var(--ink2)}
.contents li>a:hover b{text-decoration:underline}
.contents .c-sub{display:block;margin:.375rem 0 0 2rem;font-size:.75rem}
.contents .c-sub a{color:var(--ink2)}
.totop{position:fixed;right:1.25rem;bottom:1.25rem;z-index:6;padding:.5rem .875rem;background:var(--ink);color:#fff;font-size:.8125rem;font-weight:600;text-decoration:none}
.totop:hover{background:#000}
.sh p{color:var(--ink2);max-width:78ch}
.now-top{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:2.5rem;align-items:end;margin-bottom:2rem}
h1{font-size:2rem;line-height:1.15;letter-spacing:-.02em;max-width:22ch;text-wrap:balance}
.lede{color:var(--ink2);font-size:.9375rem;max-width:62ch}
.tiles{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));margin-top:2.25rem;border-top:2px solid var(--ink);border-bottom:1px solid var(--rule)}
.tile{display:flex;flex-direction:column;min-width:0;padding:.875rem 1.125rem 1rem;border-left:1px solid var(--rule)}
.tile:first-child{border-left:0;padding-left:0}
.t-k{font-size:.75rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink);text-decoration:none}
.t-k::after{content:" ↓";color:var(--ink2);font-weight:400}
.t-k:hover{text-decoration:underline}
.t-i{font-size:.75rem;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.t-v{font-size:2rem;font-weight:600;line-height:1.05;margin-top:.625rem;font-variant-numeric:tabular-nums;letter-spacing:-.01em;white-space:nowrap}
.t-v small{font-size:.875rem;font-weight:500;color:var(--ink2);margin-left:.25rem;letter-spacing:0}
.t-s{font-size:.875rem;font-weight:600;margin-top:.125rem}
.t-c{font-size:.75rem;color:var(--ink2);font-variant-numeric:tabular-nums;margin-top:.125rem;min-height:2.25em}
.spark{display:block;width:100%;height:40px;margin-top:.5rem;overflow:visible}
.t-d{font-size:.6875rem;color:var(--ink2);margin-top:.375rem}
.readout{grid-column:auto;display:flex;flex-wrap:wrap;gap:.25rem 2rem;margin-top:.875rem;font-variant-numeric:tabular-nums}
.ro{font-size:.9375rem}
.ro-k{font-size:.75rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2);margin-right:.25rem}
.ro b{font-size:1.125rem}
.ro-c{font-size:.8125rem;color:var(--ink2);margin-left:.25rem}
.findings{list-style:none;margin:0;padding:0;display:grid;gap:.5rem;max-width:68ch}
.findings li{font-size:1rem;line-height:1.45;color:var(--ink2);padding-left:.875rem;border-left:2px solid var(--rule);font-variant-numeric:tabular-nums}
.findings li b{color:var(--ink);font-weight:600}
.mlink{color:var(--ink2);font-size:.75rem;text-transform:uppercase;letter-spacing:.06em;margin-left:.125rem}
.mlink::after{content:" ↓"}
.tw .nt .i{display:inline-block;width:1rem;height:1rem;line-height:1rem;text-align:center;border:1px solid var(--rule);border-radius:50%;font-size:.625rem;color:var(--ink2);font-style:italic;cursor:help}
.tw .nt[data-tip]{cursor:help}
.hx-note{color:var(--ink2);font-size:.875rem;max-width:90ch;margin-bottom:1.75rem}
.hx-sub{font-size:1rem;margin:3rem 0 1.25rem}
.ht.hx td{min-width:4.25rem}
.ht.hx tbody th{position:sticky;left:0;z-index:1;background:#fff}
.ht.hx tr.now-row th{font-weight:700}
.nowtag{display:inline-block;margin-left:.375rem;padding:0 .3rem;font-size:.6875rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#fff;background:var(--ink);vertical-align:.1em}
.mgrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 3rem;align-items:start}
.mgrid details{border-top:1px solid var(--rule);padding:.25rem 0}
.mgrid summary{cursor:pointer;font-weight:600;font-size:.9375rem;padding:.625rem 0;list-style-position:inside}
.mgrid summary:hover{text-decoration:underline}
.mgrid ul{margin:.25rem 0 1rem 1.1rem;padding:0;display:grid;gap:.5rem}
.mgrid li{font-size:.8125rem;line-height:1.55;color:var(--ink2)}
.mgrid li b{color:var(--ink)}
.seg,.bseg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--ink);margin:0 0 1.5rem}
.bseg{margin:0;flex-wrap:nowrap}
.bseg button{font:inherit;font-size:.75rem;font-weight:600;padding:.3rem .55rem;white-space:nowrap;border:0;background:#fff;color:var(--ink);cursor:pointer}
.bseg button+button{border-left:1px solid var(--ink)}
.bseg button[aria-pressed=true]{background:var(--ink);color:#fff}
.bom-ctl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:.5rem .75rem;align-items:center;margin-bottom:1rem}.bom-ctl .lab{font-size:.75rem;color:var(--ink2)}.bom-ctl .scrollx{scrollbar-width:none}
.bom-fig img{width:100%;height:auto;display:block}.bom-fig img[hidden]{display:none}.bom-miss{font-size:.875rem;color:var(--ink2)}
.seg button{font:inherit;font-size:.875rem;font-weight:600;padding:.4rem 1rem;border:0;background:#fff;color:var(--ink);cursor:pointer}
.seg button+button{border-left:1px solid var(--ink)}
.seg button[aria-selected=true]{background:var(--ink);color:#fff}
.hpanel>figure .ht.hx{width:100%;table-layout:fixed}
.hpanel>figure .ht.hx th:first-child{width:7.5rem}
.ss-keys{list-style:none;margin:0 0 1rem;padding:0;display:flex;flex-wrap:wrap;gap:1rem 2.5rem;grid-column:1/-1}
.ss-keys li{display:flex;flex-direction:column}
.ss-keys b{font-size:1.5rem;font-weight:600;font-variant-numeric:tabular-nums;line-height:1.15}
.ss-keys span{font-size:.8125rem;color:var(--ink2)}
#samstrat>p{grid-column:1/-1;max-width:80ch}
.ss-grid{grid-column:1/-1;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:2.5rem 3rem;margin-top:1.5rem}
.ss-grid .ss-wide{grid-column:1/-1}
@media (max-width:760px){.ss-grid{grid-template-columns:1fr}}
.hero{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,7fr);gap:3rem;align-items:start;padding-top:.5rem}
.hero-text h1{margin:.375rem 0 1.5rem}
.kicker{font-size:.75rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2)}
.hero .findings li{font-size:.9375rem}
.hero .tiles{margin-top:0;grid-template-columns:repeat(3,minmax(0,1fr))}
.hero .tile:nth-child(3n+1){border-left:0;padding-left:0}
.hero .tile:nth-child(n+4){border-top:1px solid var(--rule)}
@media (max-width:1100px){.contents ol{grid-template-columns:repeat(2,minmax(0,1fr))}.hero{grid-template-columns:1fr;gap:2rem}}
@media (max-width:760px){
  .hero{gap:1.5rem}.hero-text{display:contents}
  .hero .kicker{order:0}.hero h1{order:1;margin:0}.hero .tiles{order:2}.hero .findings{order:3}
  .hero .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
  .hero .tile:nth-child(n){border-left:1px solid var(--rule);padding-left:.875rem;border-top:0}
  .hero .tile:nth-child(2n+1){border-left:0;padding-left:0}
  .hero .tile:nth-child(n+3){border-top:1px solid var(--rule)}}
.disclaimer{font-size:.8125rem;color:var(--ink2);max-width:90ch;margin-top:1.25rem;padding-left:.75rem;border-left:2px solid var(--rule)}
.stalebox{font-size:.875rem;max-width:90ch;margin-top:.75rem;padding:.5rem .75rem;border-left:3px solid var(--warm);background:var(--wash)}
.tw .stale{display:block;font-size:.75rem;color:var(--warm);font-weight:600}
.mx{display:grid;row-gap:0}
.mx-h,.mx-r{display:contents}
.mx-yr{font-size:.75rem;font-weight:600;white-space:nowrap;overflow:visible;padding-bottom:.125rem}
.mx-now{text-align:right;color:var(--ink2);font-weight:500}
.mx-mo span{font-size:.625rem;color:var(--ink2);text-align:center;padding-bottom:.375rem}
.mx-l{display:flex;gap:.5rem;align-items:center;font-size:.8125rem;white-space:nowrap;padding-right:.75rem;height:1.625rem}
.mx-g{width:5.75rem;flex:none;color:var(--ink2);font-size:.75rem}
.mx-c{height:1.625rem;border-right:1px solid rgba(255,255,255,.55)}
.mx-c.jan{border-left:1px solid rgba(20,23,26,.55)}
.mx-c.over{box-shadow:inset 0 -3px 0 rgba(20,23,26,.8)}
.mx-mid{display:none;font-style:normal}
.toend{direction:rtl}.toend>*{direction:ltr}
.reading{font-size:.9375rem;margin-bottom:.875rem}.reading b{font-size:1.375rem;font-weight:600;margin-right:.375rem;letter-spacing:-.01em}.reading span{display:block;color:var(--ink2);font-size:.8125rem}
.mx-first>*{margin-top:.5rem}
.mx-r:first-of-type>*{margin-top:0}
.mx-v{display:flex;align-items:baseline;justify-content:flex-end;gap:.3rem;padding-top:.3rem;height:1.625rem;white-space:nowrap}
.mx-v b{font-weight:600;font-size:.8125rem}
.mx-v small{font-size:.6875rem;color:var(--ink2);min-width:1.4rem}
.key{display:flex;align-items:center;gap:.75rem;margin-top:1rem;font-size:.75rem;color:var(--ink2)}
.key .ramp{display:flex;width:12rem;height:.625rem}
.key .ramp span{flex:1}
figcaption,.cap{font-size:.8125rem;color:var(--ink2);line-height:1.5;margin-top:.625rem;max-width:80ch}
figcaption b,.cap b{color:var(--ink);font-weight:600}
.src{display:block;margin-top:.25rem}
figure{margin:0;min-width:0}
.tw{width:100%;border-collapse:collapse;font-size:.8125rem}
.tw th,.tw td{text-align:left;padding:.4375rem .75rem .4375rem 0;border-bottom:1px solid var(--grid);vertical-align:baseline}
.tw thead th{font-weight:500;color:var(--ink2);font-size:.75rem;border-bottom:1px solid var(--ink)}
.tw tbody th{font-weight:600;vertical-align:top;width:9.5rem}
.tw tr.gstart>*{border-top:1px solid var(--rule)}
.tw .num{text-align:right;white-space:nowrap}
.tw .num b{font-weight:600}
.tw .u,.tw .d,.tw .per{color:var(--ink2);white-space:nowrap}
.tw .nt{color:var(--ink2);white-space:nowrap}
.tw .sc{color:var(--ink2);font-size:.75rem;min-width:13rem}
.figs{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:3rem 3rem;margin-top:2.5rem}
.figs>figure{grid-column:span 2}
.figs>figure.half{grid-column:span 3}
.figs>figure.w2{grid-column:span 4}
.figs h3{font-size:.9375rem;margin-bottom:.625rem}
svg.ch{width:100%;height:auto;display:block;overflow:visible;font-family:"Public Sans",system-ui,sans-serif}
svg.ch .gl{stroke:var(--grid);stroke-width:1}
svg.ch .zero{stroke:#8E959D;stroke-width:1}
svg.ch .tk{stroke:#8E959D}
svg.ch .band{fill:#EEF0F2}
svg.ch .hit,svg .hz{fill:transparent}
svg .hz{cursor:crosshair}
svg.ch .hit:hover{fill:rgba(20,23,26,.07)}
svg.ch{--k:1}
svg.ch .yt{font-size:calc(12px / var(--k));fill:var(--ink2);text-anchor:end}
svg.ch .xt{font-size:calc(12px / var(--k));fill:var(--ink2)}
svg.ch .yl{font-size:calc(12px / var(--k));fill:var(--ink2);text-anchor:end}
svg.ch .bl{font-size:calc(13px / var(--k));fill:var(--ink)}
svg.ch .bv{font-size:calc(13px / var(--k));fill:var(--ink);font-weight:600}
svg.mjo{width:100%;max-width:520px;height:auto}
.mjo-wrap{display:grid;grid-template-columns:minmax(0,520px) minmax(0,22rem);gap:3rem;align-items:center}
.mjo-read .big{font-size:2rem;font-weight:600;line-height:1.1;margin-bottom:.35rem}
.mjo-read .note{margin:1rem 0;color:var(--ink2)}
@media (max-width:760px){.mjo-wrap{grid-template-columns:1fr;gap:1.25rem}}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:3rem}
.rg{display:grid;grid-template-columns:7.5rem repeat(12,minmax(0,1fr));font-size:.75rem}
.rg-h,.rg-r{display:contents}
.rg-h span{color:var(--ink2);font-size:.6875rem;text-align:center;line-height:1.2;padding-bottom:.375rem}
.rg-r span{height:2rem;display:flex;align-items:center;justify-content:center;border-right:1px solid rgba(255,255,255,.6);border-bottom:1px solid rgba(255,255,255,.6)}
.rg-r .rg-l{justify-content:flex-start;background:none;font-size:.8125rem;border:0}
.hist-note{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:3rem;margin-bottom:2rem;color:var(--ink2)}
.ht{border-collapse:collapse;width:100%;font-size:.8125rem;margin-top:.875rem}
.ht thead th{font-weight:500;color:var(--ink2);font-size:.75rem;text-align:center;padding:0 0 .375rem}
.ht tbody th{text-align:left;font-weight:500;padding-right:1rem;width:5.5rem}
.ht td{text-align:center;padding:.75rem .25rem;border:2px solid #fff;width:30%}
.ht td b{display:block;font-size:1.125rem;font-weight:600;line-height:1.1}
.ht td small{font-size:.6875rem;opacity:.85}
.ht td.now{outline:2px solid var(--ink);outline-offset:-2px}
.ht-lead{font-weight:500}
.ref{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.3fr) minmax(0,1.1fr);gap:3rem;font-size:.8125rem}
.ref h3{font-size:.875rem;margin-bottom:.75rem}
.ref ul{margin:0;padding:0;list-style:none}
.ref li{padding:.5rem 0;border-top:1px solid var(--grid);color:var(--ink2)}
.ref li b{color:var(--ink);font-weight:600}
.ref p{color:var(--ink2);margin-bottom:.75rem}
[data-tip]{cursor:help}
#tip{position:fixed;z-index:20;pointer-events:none;background:var(--ink);color:#fff;font-size:.75rem;line-height:1.35;padding:.375rem .5rem;max-width:20rem}
figure.map img,figure img{display:block;width:100%;height:auto}
figure.wide{margin-top:.5rem}
.sat{max-width:52rem;margin-top:2.75rem}
.maps4{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2rem 3rem;max-width:68rem}
.figs>figure.w3{grid-column:1/-1}
.bglink{display:inline-block;margin-left:.25rem;color:var(--ink);font-weight:500}
.bg{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:1rem 3rem;padding:2rem 0;border-top:1px solid var(--grid);align-items:start}
.bg>h3{grid-column:1/-1;font-size:1.125rem}
.bg>p{color:var(--ink);font-size:.9375rem;line-height:1.6;max-width:62ch}
.bg#history{display:block}
.bg#history>p{margin-bottom:1.25rem}
svg.sch{width:100%;height:auto;display:block;font-family:"Public Sans",system-ui,sans-serif}
svg.ch .pv{font-size:calc(12px / var(--k));font-weight:600}
.missing{color:var(--ink2);font-size:.8125rem;border:1px dashed var(--rule);padding:1rem}
footer{max-width:1320px;margin:0 auto;padding:1.25rem var(--pad) 2.5rem;border-top:1px solid var(--ink);display:flex;flex-wrap:wrap;gap:.5rem 2rem;justify-content:space-between;font-size:.75rem;color:var(--ink2)}
.scrollx{overflow-x:auto}
.rain-two{align-items:start}
.ht.rt{table-layout:fixed}.ht.rt td{width:auto}.ht.rt tbody th{width:6.5rem}
.rs{border-collapse:separate;border-spacing:2px;width:100%;min-width:44rem;font-size:.6875rem}
.rs thead th{font-weight:500;color:var(--ink2);text-align:center;padding:0 0 .25rem}.rs thead th i{font-style:normal;display:block;color:var(--ink2)}
.rs tbody th{text-align:left;font-weight:500;font-size:.75rem;padding-right:.75rem;white-space:nowrap;width:6.5rem}
.rs td{height:1.5rem;min-width:1.1rem}
.bg.im{display:block}
.imx{border-collapse:collapse;width:100%;min-width:62rem;table-layout:fixed;font-size:.75rem;line-height:1.3;margin-top:.75rem}
.imx thead th{font-weight:600;font-size:.75rem;text-align:left;vertical-align:bottom;padding:.625rem .4rem .45rem;border-bottom:2px solid var(--ink)}
.imx thead th:first-child{width:9.5rem}
.imx tbody th{text-align:left;font-weight:600;font-size:.8125rem;padding:.625rem .5rem .625rem 0;vertical-align:baseline;border-bottom:1px solid var(--grid)}
.imx td{vertical-align:baseline;padding:.625rem .4rem;border-bottom:1px solid var(--grid);color:var(--ink)}
.imx td.nil{color:#8E959D;text-align:center}
.imx td.mix{color:var(--ink2)}
.imx td:not(.nil){padding-left:1.3rem;text-indent:-.9rem}
.imx .g{display:inline-block;width:.9rem;text-indent:0;font-size:.625rem}
.imx td.up .g{color:var(--warm)}.imx td.down .g{color:var(--cool)}.imx td.mix .g{color:var(--ink2)}
.imx sup{font-size:.625rem;line-height:0;vertical-align:baseline;position:relative;top:-.45em;margin-left:.15rem}.imx sup a{text-decoration:none}
.imx .now{background:var(--wash)}.imx thead th.now{box-shadow:inset 0 3px 0 var(--ink)}
.imx tbody th,.imx thead th:first-child{position:sticky;left:0;z-index:1;background:#fff}
@media (max-width:40rem){.ht.hx{min-width:36rem}.ht.hx tbody th{position:sticky;left:0;z-index:1;background:#fff;width:6.5rem}}
.imx thead .nowtag{display:table;margin:0 0 .3rem;margin-left:0}
.imx tbody th{box-shadow:inset -1px 0 0 var(--grid)}
@media (max-width:40rem){.imx{min-width:62rem}.imx thead th:first-child{width:6.5rem}.imx tbody th{font-size:.75rem}}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.irefs{margin-top:1rem;font-size:.8125rem}.irefs summary{cursor:pointer;font-weight:600}
.irefs ol{columns:2 22rem;column-gap:2.5rem;margin:.75rem 0 0;padding-left:1.5rem}.irefs li{break-inside:avoid;margin-bottom:.375rem}
.stk{display:grid;grid-template-columns:15rem minmax(0,1fr) 6.5rem;row-gap:.25rem;min-width:44rem}
.stk-row{display:contents}
.stk-l{display:flex;flex-direction:column;justify-content:center;padding:.25rem 1rem 0 0;border-top:1px solid var(--grid)}
.stk-l b{font-weight:600;font-size:.8125rem}.stk-l span{font-size:.6875rem;color:var(--ink2)}
.stk-svg{width:100%;height:3.75rem;display:block;border-top:1px solid var(--grid)}
.stk-svg .z{stroke:#8E959D;stroke-width:1;vector-effect:non-scaling-stroke}
.stk-svg .thr{stroke:var(--ink);stroke-width:1;stroke-dasharray:3 3;vector-effect:non-scaling-stroke;opacity:.6}
.stk-svg .jan{stroke:var(--grid);stroke-width:1;vector-effect:non-scaling-stroke}
.stk-v{display:flex;flex-direction:column;align-items:flex-end;justify-content:center;padding-top:.25rem;border-top:1px solid var(--grid)}
.stk-v b{font-weight:600;font-size:.875rem}.stk-v span{font-size:.6875rem;color:var(--ink2)}
.stk-ax>div{border:0}
.stk-years{position:relative;height:1.25rem}
.stk-years span{position:absolute;top:.125rem;font-size:.6875rem;font-weight:600;color:var(--ink2);padding-left:.2rem;border-left:1px solid var(--rule)}
@media (max-width:1240px){.bar .when{display:none}}
@media (max-width:1100px){.tiles{grid-template-columns:repeat(3,minmax(0,1fr))}.tile:nth-child(3n+1){border-left:0;padding-left:0}.tile:nth-child(n+4){border-top:1px solid var(--rule)}.figs>figure{grid-column:span 3}.figs>figure.w2{grid-column:1/-1}.ref{grid-template-columns:1fr 1fr}.ref>div:first-child{grid-column:span 2}}
@media (max-width:860px){
  :root{--lab:10rem;--mxlab:10.5rem}
  .stk{grid-template-columns:9rem minmax(0,1fr) 5rem}
  .key span:last-child{display:none}
  .tw tbody th{width:8rem}
  .now-top,.two,.hist-note,.bg{grid-template-columns:1fr;gap:1.25rem}
  .sh{grid-template-columns:1fr}
  .contents ol{grid-template-columns:1fr}
  .mgrid{grid-template-columns:1fr}
  .readout{grid-column:auto}
  .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.tile{padding:.75rem .875rem .875rem}.tile:nth-child(n){border-left:1px solid var(--rule);padding-left:.875rem}.tile:nth-child(2n+1){border-left:0;padding-left:0}.tile:nth-child(n+3){border-top:1px solid var(--rule)}
  .t-v{font-size:1.625rem}
  section{padding:2.75rem 0 2.5rem}
  .sh h2{font-size:1.375rem}
  .mx{min-width:44rem}
  .mx-mid{display:inline}
  .mx-l,.mx-h>span:first-child,.mx-mo>span:first-child{position:sticky;left:0;z-index:1;background:#fff}
  .mx-l{font-size:.75rem;white-space:normal;line-height:1.1}
  .mx-g{display:none}
  .figs>figure,.figs>figure.half,.figs>figure.w2{grid-column:1/-1}
  .maps4{grid-template-columns:1fr}
  figure.wide img{min-width:46rem}
  .ref{grid-template-columns:1fr}.ref>div:first-child{grid-column:auto}
  .bar-in{height:auto;flex-wrap:wrap;gap:.125rem 1rem;padding-top:.5rem;padding-bottom:.5rem}
  .bar nav{margin-left:0;width:100%;gap:1rem;overflow-x:auto;white-space:nowrap;scrollbar-width:none;-webkit-mask-image:linear-gradient(90deg,#000 82%,transparent);mask-image:linear-gradient(90deg,#000 82%,transparent);padding-right:2rem}
  .figs .scrollx svg.ch{min-width:40rem}
  .scrollx svg.sch{min-width:34rem}
  .tw,.tw tbody,.tw tr{display:block}.tw thead{display:none}
  .tw tr{display:grid;grid-template-columns:1fr auto auto;column-gap:.5rem;padding:.5rem 0;border-bottom:1px solid var(--grid)}
  .tw th,.tw td{border:0;padding:0}
  .tw tr.gstart>*{border-top:0}.tw tr.gstart{border-top:1px solid var(--ink);margin-top:.75rem}
  .tw tbody th{grid-column:1/-1;width:auto;padding-bottom:.25rem}
  .tw .d,.tw .st,.tw .chg{font-size:.75rem;text-align:left}
  .tw .d{grid-column:1}.tw .st{grid-column:2/-1;text-align:right}
  .tw .chg{grid-column:1/-1}
  .tw .nt{grid-column:1/-1;font-size:.75rem;max-width:none}
  .tw .sc{grid-column:1/-1;max-width:none}

  h1{font-size:1.625rem}
}
"""

# Tooltips: values on hover (mouse) or tap (touch), replacing the browser's own title tooltip,
# which is slow on a mouse and never appears on a touch screen.
TIP_JS = """
(()=>{const b=document.querySelector('.totop');if(!b)return;const f=()=>{b.hidden=scrollY<900||scrollY+innerHeight>document.documentElement.scrollHeight-160};addEventListener('scroll',f,{passive:true});f();})();
(()=>{const seg=document.querySelector('.seg');if(!seg)return;const pick=k=>{seg.querySelectorAll('button').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.season===k)));
 document.querySelectorAll('.hpanel').forEach(p=>p.hidden=p.dataset.season!==k);};
 seg.addEventListener('click',e=>{const b=e.target.closest('button');if(b)pick(b.dataset.season);});pick(seg.querySelector('button').dataset.season);})();
(()=>{const open=()=>{const id=location.hash.slice(1);if(!id)return;const d=document.getElementById(id);if(d&&d.tagName==='DETAILS')d.open=true;};
 addEventListener('hashchange',open);open();})();
(()=>{const fit=s=>{const v=s.viewBox&&s.viewBox.baseVal,w=s.getBoundingClientRect().width;if(v&&v.width&&w)s.style.setProperty('--k',(w/v.width).toFixed(3));};
 const ro=new ResizeObserver(es=>es.forEach(e=>fit(e.target)));document.querySelectorAll('svg.ch').forEach(s=>{fit(s);ro.observe(s);});})();
(()=>{const t=document.getElementById('tip');let pinned=false;
function text(e){const z=e.target.closest('[data-tips]');
 if(z){const tips=z._t||(z._t=JSON.parse(z.getAttribute('data-tips')));const r=z.getBoundingClientRect();
  const f=Math.min(1,Math.max(0,(e.clientX-r.left)/r.width));
  const i=z.getAttribute('data-mode')==='slot'?Math.min(tips.length-1,Math.floor(f*tips.length)):Math.round(f*(tips.length-1));
  return tips[i];}
 const el=e.target.closest('[data-tip]');return el?el.getAttribute('data-tip'):null;}
function show(s,x,y){t.textContent=s;t.hidden=false;
 const w=t.offsetWidth,h=t.offsetHeight;let L=x+14,T=y+16;
 if(L+w>innerWidth-8)L=x-w-14; if(T+h>innerHeight-8)T=y-h-16;
 t.style.left=Math.max(8,L)+'px';t.style.top=Math.max(8,T)+'px';}
document.addEventListener('pointermove',e=>{if(e.pointerType!=='mouse'||pinned)return;
 const s=text(e); if(s)show(s,e.clientX,e.clientY); else t.hidden=true;},{passive:true});
document.addEventListener('click',e=>{const s=text(e);
 if(s){pinned=true;show(s,e.clientX,e.clientY);} else {pinned=false;t.hidden=true;}});
addEventListener('scroll',()=>{pinned=false;t.hidden=true;},{passive:true});})();
"""

built = dt.datetime.now(dt.timezone.utc).strftime("%-d %b %Y, %H:%M UTC")
last_lbl = month_name(last_month + "-15", "%B %Y")
_fig = [0]


def F():
    _fig[0] += 1
    return f"Fig. {_fig[0]}."


def png_size(rel):
    """Width and height of a PNG or GIF in the data folder (for layout without jumps), or None if missing."""
    path = os.path.join(DATA, rel)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:4] == b"GIF8":                                  # GIF: width and height, little-endian, at bytes 6-9
        return int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return (800, 500)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def img(rel, alt, first=False):
    wh = png_size(rel)
    if not wh:
        return f'<p class="missing">Not available this week ({esc(rel)}).</p>'
    load = 'fetchpriority="high"' if first else 'loading="lazy" decoding="async"'
    return f'<img src="{esc(rel)}" alt="{esc(alt)}" width="{wh[0]}" height="{wh[1]}" {load}>'


# ---------------------------------------------------------------------------
# Driver tiles: one cell per driver with its latest value, state, change and a sparkline.
# The same readout heads each indicator section.
# ---------------------------------------------------------------------------
def state_col(st):
    if any(w in st for w in ("El Niño", "Positive", "Warmer", "warm", "Above positive", "strong")):
        return WARM_T
    if any(w in st for w in ("La Niña", "Negative", "Cooler", "cool", "Below negative", "weak vortex")):
        return COOL_T
    return INK


def spark(vals, tips, band=None, bars=False, ref=None, H=40, W=200):
    """A small chart with no axes: the zero line, an optional threshold band and an optional reference line
    (dashed). Stretched to the tile's width; strokes keep their width. Hover or tap reads any value."""
    vv = [v for v in vals + (ref or []) if v is not None] + ([band, -band] if band else [0])
    lo, hi = min(vv + [0]), max(vv + [0])
    pad = (hi - lo) * 0.08 or 1
    lo, hi = lo - pad, hi + pad
    Y = lambda v: (hi - v) / (hi - lo) * H
    n = len(vals)
    o = [f'<svg class="spark" viewBox="0 0 {W} {H}" preserveAspectRatio="none" aria-hidden="true">']
    if band:
        o.append(f'<rect x="0" y="{Y(band):.1f}" width="{W}" height="{Y(-band) - Y(band):.1f}" fill="#EEF0F2"/>')
    o.append(f'<line x1="0" x2="{W}" y1="{Y(0):.1f}" y2="{Y(0):.1f}" stroke="#8E959D" stroke-width="1" vector-effect="non-scaling-stroke"/>')
    if ref:
        pts = [(i * W / max(1, len(ref) - 1), Y(v)) for i, v in enumerate(ref) if v is not None]
        o.append('<path d="M' + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + f'" fill="none" stroke="{INK2}" stroke-width="1" '
                 'stroke-dasharray="3 3" vector-effect="non-scaling-stroke"/>')
    if bars:
        bw = W / n
        for i, v in enumerate(vals):
            if v is None:
                continue
            y0, y1 = sorted((Y(0), Y(v)))
            o.append(f'<rect x="{i * bw + bw * .15:.1f}" y="{y0:.1f}" width="{bw * .7:.1f}" height="{max(y1 - y0, .6):.1f}" '
                     f'fill="{RDBU[4] if v > 0 else RDBU[0]}"/>')
    else:
        pts = [(i * W / max(1, n - 1), Y(v)) for i, v in enumerate(vals) if v is not None]
        o.append('<path d="M' + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + f'" fill="none" stroke="{INK}" stroke-width="1.6" '
                 'stroke-linejoin="round" vector-effect="non-scaling-stroke"/>')
    o.append(hover_zone(0, 0, W, H, tips, "slot" if bars else "point"))
    o.append("</svg>")
    return "".join(o)


def arrow(ch):
    return "" if ch is None else ("▲ " if ch > 0 else "▼ " if ch < 0 else "▬ ")


TILE = []   # (section id, short name, index name, value html, state, change text, spark, when)


def add_tile(sec, name, what, val, unit, state, change, when, sp):
    TILE.append((sec, name, what, val, unit, state, change, when, sp))


# ENSO: weekly relative Niño 3.4
_rv = roni[-1]
add_tile("enso", "ENSO", "Relative Niño 3.4, weekly", fmt_signed(n34["value"], 2), "°C", n34["state"].replace(" levels", ""),
         f"{arrow(n34['change'])}{fmt_signed(n34['change'], 2)} in {n34['change_period']} · RONI {fmt_signed(_rv['roni'])} ({_rv['season']})",
         f"52 weeks to {nice_date(n34['as_of'])}",
         spark([r["rnino34"] for r in relw], [f"Week ending {nice_date(r['date'])}: {fmt_signed(r['rnino34'])} °C" for r in relw], band=0.8))
# SOI: the Bureau's Troup SOI when it was read, else CPC's standardised SOI
_bs = (outl.get("bom_soi") or {}).get("rows", [])
if _bs:
    _r = next(r for r in by_driver["ENSO"] if r["index"].startswith("SOI (Bureau"))
    add_tile("enso", "SOI", "Bureau Troup SOI, monthly", fmt_signed(_r["value"], 1), "", _r["state"],
             f"{arrow(_r['change'])}{fmt_signed(_r['change'], 1)} in {_r['change_period']} · threshold ±7",
             "24 months to " + month_name(_r["as_of"], "%b %Y"),
             spark([r["soi"] for r in _bs[-24:]], [f"{month_name(r['date'], '%b %Y')}: SOI {fmt_signed(r['soi'], 1)}" for r in _bs[-24:]], band=7, bars=True))
else:
    _r = status["SOI (standardised)"]
    add_tile("enso", "SOI", "CPC SOI, monthly", fmt_signed(_r["value"], 1), "std", _r["state"],
             f"{arrow(_r['change'])}{fmt_signed(_r['change'], 1)} in {_r['change_period']} · threshold ±1",
             "24 months to " + month_name(_r["as_of"], "%b %Y"),
             spark([r["soi"] for r in soi_m[-24:]], [f"{month_name(r['date'], '%b %Y')}: SOI {fmt_signed(r['soi'], 1)} std" for r in soi_m[-24:]], band=1, bars=True))
# IOD: weekly DMI
_dm = status["DMI monthly"]
add_tile("iod", "IOD", "Dipole Mode Index, weekly", fmt_signed(dmiw["value"]), "°C", dmiw["state"],
         f"{arrow(dmiw['change'])}{fmt_signed(dmiw['change'])} in {dmiw['change_period']} · {month_name(_dm['as_of'], '%b')} {fmt_signed(_dm['value'])}",
         f"52 weeks to {nice_date(dmiw['as_of'])}",
         spark([r["dmi"] for r in dmi_w], [f"Week ending {nice_date(r['date'])}: DMI {fmt_signed(r['dmi'])} °C" for r in dmi_w], band=0.4))
# SAM: monthly CPC index
add_tile("south", "SAM", "CPC AAO index, monthly", fmt_signed(samr["value"]), "", samr["state"],
         f"{arrow(samr['change'])}{fmt_signed(samr['change'])} in {samr['change_period']} · threshold ±1",
         "24 months to " + month_name(samr["as_of"], "%b %Y"),
         spark([r["sam"] for r in sam[-24:]], [f"{month_name(r['date'], '%b %Y')}: SAM {fmt_signed(r['sam'])}" for r in sam[-24:]], band=1, bars=True))
# MJO: phase and amplitude over the last 40 days
_m = mjo[-1]
add_tile("tropics", "MJO", "ROMI phase and amplitude", f"Phase {_m['phase']}", "", "active" if _m["amp"] >= 1 else "weak",
         f"amplitude {_m['amp']:.2f} · active at 1 or more", "40 days to " + nice_date(_m["date"]),
         spark([r["amp"] for r in mjo[-40:]], [f"{nice_date(r['date'])}: phase {r['phase']}, amplitude {r['amp']:.2f}" for r in mjo[-40:]], band=1))
# Polar vortex: wind at 60S, 10 hPa this year against the daily mean
_vx = outl.get("vortex_u60_10", {}).get("rows", [])
_vo = [r for r in _vx if r["u"] is not None and not r["fcst"]]
if _vo:
    _o = _vo[-1]
    _st = ("easterly" if _o["u"] < 0 else "strong" if _o["u"] > _o["p90"] else "weak vortex" if _o["u"] < _o["p10"] else "near normal")
    _seen = [r for r in _vx if r["date"] <= _o["date"]]
    add_tile("strat", "Vortex", "Wind at 60°S, 10 hPa", fmt_signed(_o["u"], 1), "m/s", _st,
             f"{fmt_signed(_o['u'] - _o['mean'], 1)} against the mean for {dt.date.fromisoformat(_o['date']):%-d %b}",
             f"This year to {nice_date(_o['date'])}; dashed = mean",
             spark([r["u"] for r in _seen], [f"{nice_date(r['date'])}: {fmt_signed(r['u'], 1)} m/s (mean {fmt_signed(r['mean'], 1)})" for r in _seen],
                   ref=[r["mean"] for r in _seen]))


def tile_html(t):
    sec, name, what, val, unit, state, change, when, sp = t
    return (f'<div class="tile"><a class="t-k" href="#{sec}">{esc(name)}</a><span class="t-i">{esc(what)}</span>'
            f'<span class="t-v">{esc(val)}{f"<small>{esc(unit)}</small>" if unit else ""}</span>'
            f'<span class="t-s" style="color:{state_col(state)}">{esc(state[0].upper() + state[1:])}</span>'
            f'<span class="t-c">{esc(change)}</span>{sp}<span class="t-d">{esc(when)}</span></div>')


tiles_html = '<div class="tiles" aria-label="Latest value of each driver">' + "".join(tile_html(t) for t in TILE) + "</div>"


def readout(sec):
    """The section's tiles as one line under its heading: value, state, change, date."""
    out = []
    for t in TILE:
        if t[0] != sec:
            continue
        _, name, what, val, unit, state, change, when, _sp = t
        out.append(f'<span class="ro"><span class="ro-k">{esc(name)}</span> <b>{esc(val)}{(" " + esc(unit)) if unit else ""}</b> '
                   f'<span style="color:{state_col(state)};font-weight:600">{esc(state)}</span> '
                   f'<span class="ro-c">{esc(change.split(" · ")[0])} · {esc(when.split(" to ")[-1].split(";")[0])}</span></span>')
    return f'<p class="readout">{"".join(out)}</p>' if out else ""


# Key findings: numbers first, one line each. Full wording of the qualifications lives in Methods.
def _season_now():
    m = dt.date.fromisoformat(n34["as_of"]).month
    return {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM", 6: "JJA", 7: "JJA", 8: "JJA"}.get(m, "SON")


findings = []
_hd = head.split(",")[0]
_hd = _hd[2:] if _hd.startswith("A ") else _hd
_f = f"<b>{esc(_hd[0].upper() + _hd[1:])}.</b> RONI {fmt_signed(rv)} °C ({roni_now['season']} {roni_now['year']})"
if cur_peak and cur_peak["rank"] <= 5:
    _f += f", {['', 'the strongest', 'second', 'third', 'fourth', 'fifth'][cur_peak['rank']]}{'' if cur_peak['rank'] == 1 else ' strongest'} since 1950"
_djf0 = next((r for r in outl.get("enso_strengths", {}).get("rows", []) if r["season"] == "DJF"), None)
if _djf0:
    _f += f"; NOAA gives {_djf0['p'][-1]}% for December–February RONI ≥ +2.0 °C"
findings.append(_f + ".")
_dm0 = status["DMI monthly"]
_f = (f"<b>{esc(iod.replace('IOD', 'IOD'))}{'' if iod != 'Neutral' else ' IOD'}.</b> DMI {fmt_signed(dmiw['value'])} °C (week to {nice_date(dmiw['as_of'])}), "
      f"{fmt_signed(_dm0['value'])} °C in {month_name(_dm0['as_of'], '%B')}")
if iod != "Neutral" and dt.date.fromisoformat(dmiw["as_of"]).month in (11, 12, 1, 2):
    _f += "; IOD events usually decay once the monsoon arrives"
findings.append(_f + ".")
_sam_line = f"<b>SAM {esc(samr['state'].lower())}.</b> {fmt_signed(samr['value'])} in {month_name(samr['as_of'], '%B')} (monthly threshold ±1)"
_seas = classes["SAM"].replace(" SAM", "").lower()                     # the seasonal state the history tables use
if _seas != samr["state"].lower():
    _sam_line += f"; the last three months average {fmt_signed(_sam3)}, {_seas} against the ±0.5 seasonal threshold used in Background"
findings.append(_sam_line + ".")
_sn = _season_now()
_hk = comp.get(f"Australia|{_sn}|{'IOD' if _sn in ('JJA', 'SON') else 'SAM'}|{classes['ENSO']}|Any")
if classes["ENSO"] != "Neutral" and _hk and _hk["n"] >= 5:
    findings.append(f"<b>History.</b> {esc(classes['ENSO'])} {SEASON_WORD[_sn]} averaged {abs(_hk['anom_pct']):.0f}% "
                    f"{'below' if _hk['anom_pct'] < 0 else 'above'} the 1991–2020 average rainfall across Australia "
                    f"({_hk['n']} {SEASON_WORD[_sn]}, {_hk['first']}–{_hk['last']}).")
findings_html = '<ul class="findings">' + "".join(f"<li>{f}</li>" for f in findings) + "</ul>"


# ---------------------------------------------------------------------------
# What keeps SAM going: the spring vortex and SAM (numbers computed in pipeline/outlooks.py)
# ---------------------------------------------------------------------------
SS = outl.get("sam_strat")


def ss_lagged():
    """Bars: correlation of the Oct-Nov vortex wind with SAM in each month, October to March."""
    rows, rc = SS["lagged"], SS["r_crit_lagged"]
    W, H, L, Rm, T, B = 560, 250, 40, 10, 24, 40
    pw, ph = W - L - Rm, H - T - B
    Y = lambda v: T + (0.8 - v) / 1.0 * ph            # axis -0.2 to 0.8
    o = [f'<svg class="ch" viewBox="0 0 {W} {H}" role="img" aria-label="Correlation of the spring vortex with SAM in each month from October to March">']
    for t in (0, 0.2, 0.4, 0.6, 0.8):
        o.append(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID if t else "#8E959D"}"/>'
                 f'<text x="{L - 6}" y="{Y(t) + 4:.1f}" class="yt">{t:.1f}</text>')
    o.append(f'<text x="{L - 6}" y="12" class="yl">r</text>')
    o.append(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(rc):.1f}" y2="{Y(rc):.1f}" stroke="{INK2}" stroke-dasharray="4 3"/>'
             f'<text x="{W - Rm}" y="{Y(rc) - 5:.1f}" class="xt" style="text-anchor:end">95% significance, r = {rc:.2f}</text>')
    sw = pw / len(rows)
    for i, r in enumerate(rows):
        x0 = L + i * sw + sw * 0.18
        col = "#C3C8CD" if r["overlap"] else "#4A5058"
        y0, y1 = sorted((Y(0), Y(r["r"])))
        tip = (f"Oct–Nov vortex vs {r['month']} SAM: r = {r['r']:.2f} (detrended {r['r_detrended']:.2f}), "
               f"p = {r['p']:.3f}, n = {r['n']} years ({r['first']}–{r['last']})" + ("; overlaps the vortex months" if r["overlap"] else ""))
        o.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{sw * 0.64:.1f}" height="{max(y1 - y0, 1):.1f}" fill="{col}" data-tip="{esc(tip)}"/>'
                 f'<text x="{x0 + sw * 0.32:.1f}" y="{min(y0, y1) - 5:.1f}" class="xt" style="text-anchor:middle;font-weight:600">{r["r"]:.2f}</text>'
                 f'<text x="{x0 + sw * 0.32:.1f}" y="{H - B + 16}" class="xt" style="text-anchor:middle">{r["month"]}</text>')
    o.append(f'<text x="{L + sw:.1f}" y="{H - 6}" class="xt" style="text-anchor:middle;fill:{INK2}">same months</text>'
             f'<text x="{L + sw * 4:.1f}" y="{H - 6}" class="xt" style="text-anchor:middle;fill:{INK2}">months after</text>')
    o.append("</svg>")
    return "".join(o)


def ss_scatter():
    """Each year's Oct-Nov vortex anomaly against the following Dec-Feb SAM, with the least-squares line
    and this year's vortex marked (its summer SAM is still to come)."""
    pts, now = SS["scatter"], SS["now"]
    W, H, L, Rm, T, B = 560, 300, 58, 20, 24, 40
    xs = [r["vortex_anom"] for r in pts] + [now["vortex_anom"]]
    xlo, xhi = 10 * (min(xs) // 10), 10 * (max(xs) // 10 + 1)
    ylo, yhi = -2.0, 2.0
    X = lambda v: L + (v - xlo) / (xhi - xlo) * (W - L - Rm)
    Y = lambda v: T + (yhi - v) / (yhi - ylo) * (H - T - B)
    o = [f'<svg class="ch" viewBox="0 0 {W} {H}" role="img" aria-label="Spring vortex anomaly against the following summer SAM, one point per year">']
    for t in (-2, -1, 0, 1, 2):
        o.append(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID if t else "#8E959D"}"/>'
                 f'<text x="{L - 6}" y="{Y(t) + 4:.1f}" class="yt">{t:+d}</text>'.replace("+0", "0"))
    step = 10
    v = xlo
    while v <= xhi:
        o.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T}" y2="{H - B}" stroke="{GRID if v else "#8E959D"}"/>'
                 + ("" if v == xlo else    # the left-most label would collide with the bottom y label
                    f'<text x="{X(v):.1f}" y="{H - B + 16}" class="xt" style="text-anchor:middle">{v:+.0f}</text>'.replace("+0<", "0<")))
        v += step
    o.append(f'<text x="2" y="12" class="yl" style="text-anchor:start">Dec–Feb SAM</text>'
             f'<text x="{W - Rm}" y="{H - 4}" class="xt" style="text-anchor:end">Oct–Nov vortex wind, m/s from the {SS["clim_period"]} mean</text>')
    a, b = SS["fit"]
    o.append(f'<line x1="{X(xlo):.1f}" y1="{Y(a * xlo + b):.1f}" x2="{X(xhi):.1f}" y2="{Y(a * xhi + b):.1f}" stroke="{INK2}" stroke-width="1.2"/>')
    o.append(f'<line x1="{X(now["vortex_anom"]):.1f}" x2="{X(now["vortex_anom"]):.1f}" y1="{T}" y2="{H - B}" stroke="{WARM_T}" stroke-width="1.5" stroke-dasharray="5 3"/>'
             f'<text x="{X(now["vortex_anom"]) - 6:.1f}" y="{T + 12}" class="xt" style="text-anchor:end;fill:{WARM_T};font-weight:600">{now["year"]}: {now["vortex_anom"]:+.1f} m/s</text>')
    for r in pts:
        col = RDBU[4] if r["sam_djf"] > 0 else RDBU[0]
        tip = f"{r['year']}: Oct–Nov vortex {r['vortex_anom']:+.1f} m/s; Dec {r['year']} to Feb {r['year'] + 1} SAM {r['sam_djf']:+.2f}"
        o.append(f'<circle cx="{X(r["vortex_anom"]):.1f}" cy="{Y(max(ylo, min(yhi, r["sam_djf"]))):.1f}" r="4.5" fill="{col}" fill-opacity=".85" stroke="#fff" stroke-width=".8" data-tip="{esc(tip)}"/>')
    o.append("</svg>")
    return "".join(o)


def ss_persist():
    """Bars: SAM's correlation with the next month's SAM, by starting month."""
    rows, rc = SS["persistence"], SS["r_crit_persist"]
    W, H, L, Rm, T, B = 1100, 190, 40, 10, 34, 26
    pw, ph = W - L - Rm, H - T - B
    Y = lambda v: T + (0.6 - v) / 0.6 * ph
    o = [f'<svg class="ch" viewBox="0 0 {W} {H}" role="img" aria-label="Correlation of SAM with the following month, by starting month">']
    for t in (0, 0.2, 0.4, 0.6):
        o.append(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID if t else "#8E959D"}"/>'
                 f'<text x="{L - 6}" y="{Y(t) + 4:.1f}" class="yt">{t:.1f}</text>')
    o.append(f'<text x="2" y="10" class="yl" style="text-anchor:start">r</text>'
             f'<line x1="{L}" x2="{W - Rm}" y1="{Y(rc):.1f}" y2="{Y(rc):.1f}" stroke="{INK2}" stroke-dasharray="4 3"/>')
    sw = pw / 12
    mn = "JFMAMJJASOND"
    full = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for i, r in enumerate(rows):
        x0 = L + i * sw + sw * 0.18
        tip = f"{full[i]} to {full[(i + 1) % 12]}: r = {r['r']:.2f}, p = {r['p']:.3f}, n = {r['n']} years"
        o.append(f'<rect x="{x0:.1f}" y="{Y(r["r"]):.1f}" width="{sw * 0.64:.1f}" height="{Y(0) - Y(r["r"]):.1f}" '
                 f'fill="{"#7C838B" if i in (9, 10, 11) else "#B9BEC4"}" data-tip="{esc(tip)}"/>'
                 f'<text x="{x0 + sw * 0.32:.1f}" y="{H - B + 16}" class="xt" style="text-anchor:middle">{mn[i]}</text>')
    o.append("</svg>")
    return "".join(o)


DECILE_WORD = {1: "very much below average", 2: "below average", 3: "below average", 4: "average", 5: "average",
               6: "average", 7: "average", 8: "above average", 9: "above average", 10: "very much above average"}


BOM_MAP_TYPES = [("decile", "Deciles"), ("percent", "% of average"), ("anomaly", "Difference from average"), ("totals", "Totals")]
BOM_MAP_PERIODS = [("daily", "Day"), ("week", "Week"), ("month", "Month"), ("3month", "3 months"), ("6month", "6 months"),
                   ("12month", "12 months"), ("24month", "24 months"), ("36month", "36 months")]


def bom_maps(span3):
    """The Bureau's own rainfall maps, loaded straight from bom.gov.au by the reader's browser (nothing is
    downloaded by the build). Buttons pick the map type and period; if the Bureau has no map at that
    address, the figure says so and shows this page's SILO map of the last three months instead."""
    tb = "".join(f'<button type="button" data-k="type" data-v="{k}" aria-pressed="{str(k == "decile").lower()}">{esc(l)}</button>' for k, l in BOM_MAP_TYPES)
    pb = "".join(f'<button type="button" data-k="period" data-v="{k}" aria-pressed="{str(k == "3month").lower()}">{esc(l)}</button>' for k, l in BOM_MAP_PERIODS)
    fallback = img(RR["map"], f"Map of Australian rainfall for {span3} as a percentage of the 1991–2020 average") if RR else ""
    return (
        '<figure class="bom-fig"><h3>The Bureau\'s rainfall maps</h3>'
        f'<div class="bom-ctl"><span class="lab">Map</span><div class="scrollx"><div class="bseg" role="group" aria-label="Map type">{tb}</div></div>'
        f'<span class="lab">Period</span><div class="scrollx"><div class="bseg" role="group" aria-label="Period">{pb}</div></div></div>'
        '<a class="full" id="bom-a" href="https://www.bom.gov.au/climate/maps/rainfall/">'
        '<img id="bom-img" alt="Bureau of Meteorology rainfall map: deciles, last three months" loading="lazy" '
        'src="https://www.bom.gov.au/web03/ncc/www/awap/rainfall/decile/3month/colour/latest.gif"></a>'
        f'<div id="bom-miss" class="bom-miss" hidden><p>The Bureau\'s map for this choice did not load: it may not publish that combination, '
        f'or it may have moved it. See its <a href="https://www.bom.gov.au/climate/maps/rainfall/">rainfall maps</a>. '
        f'This page\'s own map of {esc(span3)} (% of the {RR.get("clim", "1991–2020")} average, from SILO) is shown instead.</p>{fallback}</div>'
        f'<figcaption><b>{F()}</b> The latest map for each choice, as published by the Bureau and loaded from bom.gov.au when you open this page; '
        'deciles rank against all years since 1900. Bureau of Meteorology, © Commonwealth of Australia, '
        '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. <a class="mlink" href="#m-rain">Method</a> '
        '<span class="src">Source: <a href="https://www.bom.gov.au/climate/maps/rainfall/">Bureau of Meteorology rainfall maps</a>.</span></figcaption></figure>')


def rain_section():
    """Recent Australian rainfall: map of the last three months, a regional table, and 24 months by region."""
    if not RR:
        return ('<section id="rain"><div class="sh"><h2><span class="num">07</span>Australian rainfall</h2>'
                '<p class="missing">Recent rainfall was not available at the last update.</p></div></section>\n')
    regs = [(k, lab) for k, lab in HX_REG]
    mlab_ = lambda ym: dt.date(int(ym[:4]), int(ym[5:7]), 1).strftime("%b %Y")
    t3 = RR["three"]
    span3 = f"{mlab_(t3[0])[:3]}–{mlab_(t3[-1])}" if t3[0][:4] == t3[-1][:4] else f"{mlab_(t3[0])} – {mlab_(t3[-1])}"
    last = mlab_(RR["last_month"])
    cols = [("m1", last), ("m3", span3), ("m12", "Last 12 months")]

    def cell(st, reg, what):
        bg, fg = ramp(max(-60, min(60, st["pct"] - 100)), 60, BRBG)
        rec = f", {st['record']} on record" if st.get("record") else ""
        tip = (f"{reg}, {what}: {st['mm']:.0f} mm, {st['pct']}% of the {RR['clim']} average; decile {st['decile']} "
               f"({DECILE_WORD[st['decile']]}{rec}) among {st['n']} years, {st['years']}")
        d = f"decile {st['decile']}" + (" · record" if st.get("record") else "")
        return f'<td style="background:{bg};color:{fg}" data-tip="{esc(tip)}"><b>{st["pct"]}%</b><small>{d}</small></td>'

    tb = ['<table class="ht rt"><thead><tr><th></th>' + "".join(f'<th scope="col">{esc(c)}</th>' for _, c in cols) + "</tr></thead><tbody>"]
    for k, lab in regs:
        r = RR["regions"].get(k)
        if not r:
            continue
        tb.append(f'<tr><th scope="row">{esc(lab)}</th>' + "".join(cell(r[c], lab, w) for c, w in cols) + "</tr>")
    tb.append("</tbody></table>")

    # 24 months by region: each cell that month's rainfall as % of its 1991-2020 average
    months = [x["month"] for x in RR["series"]["Australia"]]
    st = ['<div class="scrollx"><table class="rs"><thead><tr><th></th>']
    for i, m in enumerate(months):
        lab = dt.date(int(m[:4]), int(m[5:7]), 1).strftime("%b")[0] + (f'<i>{m[2:4]}</i>' if m[5:7] == "01" or i == 0 else "")
        st.append(f'<th scope="col">{lab}</th>')
    st.append("</tr></thead><tbody>")
    for k, lab in regs:
        st.append(f'<tr><th scope="row">{esc(lab)}</th>')
        for x in RR["series"].get(k, []):
            bg, fg = ramp(max(-80, min(80, x["pct"] - 100)), 80, BRBG)
            tip = f"{lab}, {mlab_(x['month'])}: {x['mm']:.0f} mm, {x['pct']}% of the {RR['clim']} average"
            st.append(f'<td style="background:{bg}" data-tip="{esc(tip)}"></td>')
        st.append("</tr>")
    st.append("</tbody></table></div>")

    src = SRC_("silo", note=": computed here")
    return (
        '<section id="rain">\n'
        '<div class="sh"><h2><span class="num">07</span>Australian rainfall</h2>'
        f'<p>The Bureau\'s own rainfall maps, for any period it publishes, beside regional figures to the end of {esc(last)} computed here '
        f'from SILO\'s grids of Bureau of Meteorology observations, against the {RR["clim"]} average and every year since 1900.</p></div>\n'
        '<div class="two rain-two">'
        f'{bom_maps(span3)}'
        f'<figure><h3>By region</h3>{"".join(tb)}<figcaption><b>{F()}</b> % of the {RR["clim"]} average and decile among all years since 1900 '
        '(1 = driest tenth, 10 = wettest tenth). Regions as in the history tables. Hover a cell for totals. '
        f'<a class="mlink" href="#m-rain">Method</a> {src}</figcaption></figure></div>\n'
        f'<figure style="margin-top:2.5rem"><h3>Month by month, last 24 months</h3>{"".join(st)}'
        f'<figcaption><b>{F()}</b> Each month\'s rainfall as % of its {RR["clim"]} average: brown drier, green wetter, saturating at ±80 percentage points. '
        f'Hover a cell for the value. <a class="mlink" href="#m-rain">Method</a> {src}</figcaption></figure>\n'
        '</section>\n')


def impacts_block():
    """Matrix of typical impacts: rows are impacts, columns driver states. Each cell is a short claim,
    its fuller sentence on hover, and numbered links to the reference list below the table."""
    num = {k: i + 1 for i, k in enumerate(IM.REFS)}                # reference numbers, in list order
    _m = mjo[-1]
    now = {"elnino": classes["ENSO"] == "El Niño", "lanina": classes["ENSO"] == "La Niña",
           "piod": classes["IOD"] == "Positive IOD", "niod": classes["IOD"] == "Negative IOD",
           "psam": classes["SAM"] == "Positive SAM", "nsam": classes["SAM"] == "Negative SAM",
           "mjo": _m["amp"] >= 1, "wvortex": bool(SS) and SS["now"]["vortex_anom"] < 0}
    tip_now = {"elnino": NOW_TIP["ENSO"], "lanina": NOW_TIP["ENSO"], "piod": NOW_TIP["IOD"], "niod": NOW_TIP["IOD"],
               "psam": NOW_TIP["SAM"], "nsam": NOW_TIP["SAM"],
               "mjo": f"Phase {_m['phase']}, amplitude {_m['amp']:.2f}: check the phase in the cell",
               "wvortex": "This spring's Oct–Nov vortex was weaker than average"}
    mark = {"up": ("▲", "more"), "down": ("▼", "less"), "mix": ("◆", "mixed")}
    h = ['<div class="scrollx"><table class="imx"><thead><tr><th scope="col"><span class="sr">Impact</span></th>']
    for k, lab in IM.COLS:
        tag = (f' <span class="nowtag" data-tip="{esc(tip_now.get(k, "Today\'s state, from the table at the top"))}">now</span>'
               if now[k] else "")
        h.append(f'<th scope="col" class="{"now" if now[k] else ""}">{tag}{esc(lab)}</th>')
    h.append("</tr></thead><tbody>")
    for row, cells in IM.ROWS:
        h.append(f'<tr><th scope="row">{esc(row)}</th>')
        for k, lab in IM.COLS:
            cls = "now" if now[k] else ""
            if k not in cells:
                h.append(f'<td class="nil {cls}" data-tip="{esc(f"{row}, {lab}: no established signal in the studies read")}">·</td>')
                continue
            m, short, full, refs = cells[k]
            g, word = mark[m]
            who = "; ".join(IM.REFS[r][0] for r in refs)
            sup = ",".join(f'<a href="#ir-{n}">{n}</a>' for n in sorted(num[r] for r in refs))
            h.append(f'<td class="{m} {cls}" data-tip="{esc(f"{lab}, {row.lower()}: {full} ({who})")}">'
                     f'<span class="g" aria-label="{word}">{g}</span>{esc(short)}<sup>{sup}</sup></td>')
        h.append("</tr>")
    h.append("</tbody></table></div>")
    refs = "".join(f'<li id="ir-{num[k]}">{esc(a)}. <a href="{u}">{esc(t)}</a>. <i>{esc(j)}</i>.</li>'
                   for k, (a, t, j, u) in IM.REFS.items())
    return ('<div class="bg im" id="impacts"><h3>What typically happens</h3>'
            '<p class="hx-note">What each driver state has tended to bring, from published studies. '
            '▲ more of the impact, ▼ less, ◆ mixed or caveated, · no established signal. Hover or tap a cell for the detail; '
            'numbers link to the sources. Effects vary from event to event and drivers interact: history, not a forecast. '
            '<a class="mlink" href="#m-impacts">Method</a></p>'
            + "".join(h) + f'<details class="irefs"><summary>Sources ({len(IM.REFS)})</summary><ol>{refs}</ol></details></div>\n')


def ss_block():
    if not SS:
        return ""
    now, d, lg = SS["now"], SS["djf"], SS["lagged"]
    dec, jan = lg[2], lg[3]
    ords = {1: "strongest", 2: "second strongest", 3: "third strongest", 4: "fourth strongest", 5: "fifth strongest"}
    rank = ords.get(now["rank_strongest"], f"number {now['rank_strongest']} of {now['of']}")
    strong = now["vortex_anom"] > 0
    return (
        '<div class="bg" id="samstrat"><h3>What keeps SAM going: the stratosphere</h3>'
        f'<ul class="ss-keys"><li><b>{now["vortex_anom"]:+.1f} m/s</b><span>{now["year"]} spring vortex (Oct–Nov), '
        f'{rank if now["rank_strongest"] <= 5 else rank} since {min(r["year"] for r in SS["scatter"])}</span></li>'
        f'<li><b>r = {dec["r"]:.2f} · {jan["r"]:.2f}</b><span>with December and January SAM (n = {dec["n"]})</span></li>'
        f'<li><b>r = {d["r"]:.2f}</b><span>with Dec–Feb SAM; {d["r_detrended"]:.2f} with trends removed</span></li></ul>'
        f'<p>Vortex anomalies are followed by SAM anomalies of the same sign that last for more than two months ({cite("thompson05")}); '
        f'weak spring vortices bring negative SAM and hot, dry extremes in eastern Australia ({cite("lim19")}). '
        f'Since 1980 the link holds into January and is gone by March. This spring\'s vortex was '
        f'{"strong" if strong else "weak"}, which in past years has {"favoured positive" if strong else "favoured negative"} SAM into early summer: history, not a forecast.</p>'
        '<div class="ss-grid">'
        f'<figure><h3>Spring vortex and SAM, month by month</h3>{ss_lagged()}<figcaption><b>{F()}</b> Correlation of the Oct–Nov vortex wind with each month\'s SAM; '
        f'light bars overlap the vortex months. <a class="mlink" href="#m-samstrat">Method</a> {SRC_("ozone", "aao", note=": correlations computed here")}</figcaption></figure>'
        f'<figure><h3>Spring vortex against the following summer\'s SAM</h3>{ss_scatter()}<figcaption><b>{F()}</b> One point per year, {SS["scatter"][0]["year"]}–{SS["scatter"][-1]["year"]}; '
        f'line: least-squares fit. Dashed: {now["year"]}, whose summer SAM is still to come. <a class="mlink" href="#m-samstrat">Method</a> '
        f'{SRC_("ozone", "aao", note=": computed here")}</figcaption></figure>'
        f'<figure class="ss-wide"><h3>SAM\'s own memory: correlation with the next month</h3>{ss_persist()}<figcaption><b>{F()}</b> Month to month, SAM keeps only part of its sign '
        f'(dashed: 95% significance); October to December are darker. <a class="mlink" href="#m-samstrat">Method</a> {SRC_("aao", note=": computed here")}</figcaption></figure>'
        '</div></div>\n')


def ext(key, alt, maxw=None):
    """An agency chart as published, linked to its full-size file; maxw caps the displayed width in px."""
    m = outl.get("images", {}).get(key)
    wh = png_size(m["file"]) if m else None
    w = min(wh[0], maxw) if wh and maxw else (wh[0] if wh else 9999)
    return (f'<a class="full" href="{esc(m["file"])}" title="Open full size" style="display:block;max-width:{w}px">{img(m["file"], alt)}</a>' if m
            else '<p class="missing">This chart was not available at the last update.</p>')


def ext_src(key):
    m = outl.get("images", {}).get(key)
    return f'<a href="{esc(m["page"])}">NOAA CPC</a>' if m else "NOAA CPC"


mp = maps or {}
sst_m, conv_m = mp.get("sst", {}), mp.get("convergence", {})
data_to = nice_date(max([n34["as_of"], dmiw["as_of"], mjor["as_of"]] + ([sst_m["end"]] if sst_m.get("end") else [])))
seasr_trop = next((r["value"] for r in by_driver.get("Seas", []) if r["index"].startswith("Tropical")), 0)

# How the weekly OISST index compares with NOAA's monthly ERSST-based one, for the latest month both cover.
# Weeks are assigned to the month their last day falls in; only months with at least four weeks are used.
_wk = {}
for r in relw:
    _wk.setdefault(r["date"][:7], []).append(r["rnino34"])
_mo = {r["date"][:7]: r["rnino34"] for r in rn34_m}
_both = [m for m in sorted(_wk) if m in _mo and len(_wk[m]) >= 4]
wk_cmp = ""
wk_short = ""
if _both:
    _m = _both[-1]
    _a = sum(_wk[_m]) / len(_wk[_m])
    wk_cmp = (f"Different SST analyses disagree by a few tenths of a degree in a strong event: over {month_name(_m + '-15', '%B %Y')} the weekly "
              f"values here averaged {fmt_signed(_a)} °C, against {fmt_signed(_mo[_m])} °C in NOAA's monthly ERSST-based index, and the Bureau's "
              "own weekly index (GAMSSA) ran higher than this one when compared on 9 Dec 2026 (+2.75 against +2.36 °C, week ending 8 Nov). ")
    wk_short = (f"Weekly values here ran {fmt_signed(_a - _mo[_m])} °C against NOAA's monthly index in {month_name(_m + '-15', '%B')}. ")
mlab = lambda ym, f="%B %Y": month_name(ym + "-15", f) if ym else ""


page = f"""<!doctype html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Australian climate drivers · week ending {esc(nice_date(n34['as_of']))}</title>
<meta name="description" content="{esc(head)}">
<link rel="preload" href="fonts/public-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="fonts/public-sans-latin-600-normal.woff2" as="font" type="font/woff2" crossorigin>
<style>{CSS}</style>
</head>
<body>
<span id="top"></span>
<header class="bar"><div class="bar-in">
<a class="home" href="#top" title="Back to the top">Australian climate drivers</a><span class="when">Observed, data to {data_to}</span>
<nav aria-label="Sections"><a href="#glance">At a glance</a><a href="#enso">ENSO</a><a href="#iod">IOD</a><a href="#south">SAM and seas</a><a href="#tropics">MJO and tropics</a><a href="#strat">Stratosphere</a><a href="#rain">Rainfall</a><a href="#background">Background</a><a href="#methods">Methods</a></nav>
</div></header>
<main>

<section id="now">
<div class="hero"><div class="hero-text"><p class="kicker">Week to {esc(nice_date(n34["as_of"]))}</p><h1>{esc(head)}</h1>{findings_html}</div>{tiles_html}</div>
<nav class="contents" aria-label="Contents"><h2 class="c-h">Contents</h2><ol><li><a href="#glance"><span class="num">01</span><b>At a glance</b><span>Every index's latest value and its last 36 months</span></a></li><li><a href="#enso"><span class="num">02</span><b>ENSO</b><span>Weekly index, model plumes, NOAA's outlook, record since 1950</span></a></li><li><a href="#iod"><span class="num">03</span><b>Indian Ocean Dipole</b><span>Weekly Dipole Mode Index and ECMWF's forecast plume</span></a></li><li><a href="#south"><span class="num">04</span><b>SAM and seas</b><span>Southern Annular Mode and the seas around Australia</span></a></li><li><a href="#tropics"><span class="num">05</span><b>MJO and tropics</b><span>MJO track, tropical rainfall and time–longitude charts</span></a></li><li><a href="#strat"><span class="num">06</span><b>Stratosphere</b><span>Polar vortex, wave forcing and the ozone hole</span></a></li><li><a href="#rain"><span class="num">07</span><b>Australian rainfall</b><span>Last month, three months and year, by region and month</span></a></li><li><a href="#background"><span class="num">08</span><b>Background</b><span>Past seasons, typical impacts, how the drivers work, what keeps SAM going</span></a><span class="c-sub"><a href="#history">Past seasons</a> · <a href="#impacts">Typical impacts</a> · <a href="#bg-enso">How the drivers work</a> · <a href="#samstrat">What keeps SAM going</a></span></li><li><a href="#methods"><span class="num">09</span><b>Methods</b><span>Data, definitions, thresholds and known gaps</span></a></li></ol></nav>
<p class="disclaimer">An independent summary built from public data each week. It is not a Bureau of Meteorology or NOAA product, and the states shown here are not official declarations: for those, see the <a href="https://www.bom.gov.au/climate/enso/">Bureau's Climate Driver Update</a>. The code, charts and text were prepared with the help of Claude Opus 5.5, an AI model by Anthropic, and reviewed by the author. It may contain mistakes: check key numbers against the linked sources before you rely on them.</p>
{stale_html}
<figure class="map wide"><div class="scrollx">{img("maps/drivers_map.png", "Map from the tropics to Antarctica showing sea surface temperature anomalies, with each climate driver labelled at the region it describes and its latest value", first=True)}</div>
<figcaption><b>{F()}</b> Sea surface temperature anomaly, {esc(nice_date(sst_m.get('start', n34['as_of'])))}–{esc(nice_date(sst_m.get('end', n34['as_of'])))}; traditional, so it includes the tropics-wide {fmt_signed(seasr_trop)} °C. Labels give each driver's latest value. <a class="mlink" href="#m-map">Method</a> {SRC_(*[k for k in ("oisst", "rn34", "roni", "bomsoi" if has_bomsoi else "soi", "ersst", "aao", "romi", "ozone")], note=": map drawn here")}</figcaption></figure>
</section>

<section id="glance">
<div class="sh"><h2><span class="num">01</span>At a glance</h2><p>Latest value of every index, then 36 months on one axis. Hover or tap any chart for values.</p></div>
<div class="scrollx">{table_html}</div>
<div style="margin-top:3rem"><figure>
<div class="scrollx">{''.join(stack)}</div>
<figcaption><b>{F()}</b> Monthly values to {last_lbl}: red positive, blue negative; dashed at the Bureau's thresholds. <a class="mlink" href="#m-indices">Method</a> {SRC_("rn34", "soi", "ersst", "aao", note=": SST indices computed here from ERSSTv6")}</figcaption>
</figure></div>
</section>

<section id="enso">
<div class="sh"><h2><span class="num">02</span>ENSO</h2><p>Weekly index, model plumes, NOAA's outlook and the record since 1950. <a class="bglink" href="#bg-enso">How ENSO works</a></p>{readout("enso")}</div>
<div class="figs">
<figure class="w3"><h3>Relative Niño 3.4, weekly</h3><div class="scrollx toend">{fig_enso}</div><figcaption><b>{F()}</b> Relative (red) and traditional (dashed) Niño 3.4, last 52 weeks; band ±0.8 °C. {wk_short} <a class="mlink" href="#m-weekly">Method</a> {SRC_("oisst", "rn34", "bomenso", note=": weekly index computed here from OISST")}</figcaption></figure>
<figure class="half"><h3>Model forecasts (NMME)</h3>{ext("nmme_nino34", "NMME model forecasts of Niño 3.4 for the next months, one line per model")}<figcaption><b>{F()}</b> Each model's ensemble mean. Traditional anomalies, about 1 °C above the relative index: read the timing, not the level. <a class="mlink" href="#m-plumes">Method</a> {SRC_("nmme")}</figcaption></figure>
<figure class="half"><h3>Model forecasts (ECMWF SEAS5)</h3>{ext("ecmwf_nino34", "ECMWF SEAS5 forecast of relative Niño 3.4, one line per ensemble member, with observed values as dots")}<figcaption><b>{F()}</b> Relative Niño 3.4, one red line per ensemble member; blue dots observed. © ECMWF, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. <a class="mlink" href="#m-plumes">Method</a> {SRC_("ecmwf")}</figcaption></figure>
<figure class="w3"><h3>Outlook: NOAA's official ENSO forecast</h3><div class="scrollx toend">{fig_outlook or '<p class="missing">CPC outlook not available at the last update.</p>'}</div><figcaption><b>{F()}</b> Observed RONI (left) and NOAA's chance of each strength category, in percent (right). {esc(prob_line.split(";")[0])}. <a class="mlink" href="#m-outlook">Method</a> {SRC_("cpcstr", "cpcprob", "roni")}</figcaption></figure>
<figure class="w3"><h3>ENSO since 1950</h3><div class="scrollx toend">{fig_roni}</div><figcaption><b>{F()}</b> Three-month means; band ±0.5 °C. Top peaks: {esc(peak_list)} °C. <a class="mlink" href="#m-indices">Method</a> {SRC_("roni")}</figcaption></figure>
</div>
</section>

<section id="iod">
<div class="sh"><h2><span class="num">03</span>Indian Ocean Dipole</h2><p>Weekly Dipole Mode Index and ECMWF's forecast. Events usually decay once the monsoon arrives (<a href="https://www.bom.gov.au/climate/iod/">Bureau</a>). <a class="bglink" href="#bg-iod">How the IOD works</a></p>{readout("iod")}</div>
<div class="figs">
<figure class="w3"><h3>Dipole Mode Index, weekly</h3><div class="scrollx toend">{fig_dmi}</div><figcaption><b>{F()}</b> Last 52 weeks; band ±0.4 °C. {esc(dmiw['note'].split('. ')[0])}. <a class="mlink" href="#m-indices">Method</a> {SRC_("oisst", note=": index computed here")}</figcaption></figure>
<figure class="w3"><h3>Model forecast (ECMWF SEAS5, via Copernicus)</h3>{ext("c3s_iod", "ECMWF SEAS5 forecast plume of the Dipole Mode Index, with the western and eastern pole boxes below", maxw=760)}<figcaption><b>{F()}</b> Dipole Mode Index (western minus eastern box), one line per ensemble member; dotted, ERA5 observed. Monthly anomalies against 1993–2016, so levels differ a little from the weekly DMI above. Generated using Copernicus Climate Change Service information {dt.date.today().year}. <a class="mlink" href="#m-plumes">Method</a> {SRC_("c3s", note=": chart as published")}</figcaption></figure>
</div>
</section>

<section id="south">
<div class="sh"><h2><span class="num">04</span>SAM and seas</h2><p>Monthly SAM and the seas in the boxes on the map. <a class="bglink" href="#bg-sam">How SAM works</a></p>{readout("south")}</div>
<div class="figs">
<figure class="half"><h3>Southern Annular Mode, monthly</h3>{fig_sam}<figcaption><b>{F()}</b> CPC's index, last 36 months; threshold ±1. <a class="mlink" href="#m-indices">Method</a> {SRC_("aao")}</figcaption></figure>
<figure class="half"><h3>Seas around Australia</h3>{fig_sst}<figcaption><b>{F()}</b> {month_name(by_driver['Seas'][0]['as_of'])} anomaly, °C; boxes on Fig. 1. <a class="mlink" href="#m-indices">Method</a> {SRC_("ersst", note=": box means computed here")}</figcaption></figure>
</div>
</section>

<section id="tropics">
<div class="sh"><h2><span class="num">05</span>MJO and tropics</h2><p>MJO track, the latest month's tropical rainfall, and NOAA's time–longitude charts. <a class="bglink" href="#bg-mjo">How the MJO works</a></p>{readout("tropics")}</div>
<div class="figs">
<figure class="w3 mjo-fig"><h3>MJO, last 40 days</h3><div class="mjo-wrap">{fig_mjo}<div class="mjo-read"><p class="big">Phase {mjo[-1]['phase']}</p><p>Amplitude {mjo[-1]['amp']:.2f}, {"strong" if mjo[-1]['amp'] >= 1 else "weak"} ({nice_date(mjo[-1]['date'])})</p><p class="note">Phases run anticlockwise as the pulse moves east: Indian Ocean (2–3), Maritime Continent (4–5), western Pacific (6–7), then the western hemisphere and Africa (8, 1). Hover over or tap the track for any day's phase and amplitude.</p><figcaption><b>{F()}</b> Track darkens toward {nice_date(mjo[-1]['date'])} (red dot); inside the circle = weak. <a class="mlink" href="#m-mjo">Method</a> {SRC_("romi")}</figcaption></div></div></figure>
<figure class="map w3">{img("maps/convergence.png", "Map of rainfall anomalies over the Maritime Continent and tropical western Pacific")}<figcaption><b>{F()}</b> {esc(mlab(conv_m.get('month')))} rainfall anomaly, mm/day against 1991–2020. <a class="mlink" href="#m-sources">Method</a> {SRC_("gpcp")}</figcaption></figure>
</div>
<div class="two" style="margin-top:2.5rem">
<figure><h3>Tropical convection, last 180 days</h3>{ext("olr_hov", "NOAA CPC time-longitude chart of outgoing longwave radiation anomalies near the equator over the last 180 days")}<figcaption><b>{F()}</b> OLR anomalies averaged 5°S–5°N, time running down; negative (wetter, more convection) bands that slope to the right are the MJO moving east. <a class="mlink" href="#m-mjo">Method</a> {SRC_("cpcmjo", note=": chart as published")}</figcaption></figure>
<figure><h3>Upper-level divergence, recent months</h3>{ext("vp200_hov", "NOAA CPC time-longitude chart of 200 hPa velocity potential anomalies near the equator")}<figcaption><b>{F()}</b> 200 hPa velocity potential anomalies, 5°S–5°N; negative values mark upper-level divergence above rising air, which tracks the MJO's large-scale circulation. <a class="mlink" href="#m-mjo">Method</a> {SRC_("cpcmjo", note=": chart as published")}</figcaption></figure>
</div>
</section>

<section id="strat">
<div class="sh"><h2><span class="num">06</span>Stratosphere</h2><p>Vortex strength and size, wave forcing and the ozone hole. <a class="bglink" href="#bg-strat">How the vortex reaches the surface</a></p>{readout("strat")}</div>
<div class="figs">
<figure class="w3"><h3>Polar vortex strength</h3><div class="scrollx toend">{fig_vortex}</div>{"" if fig_vortex else '<p class="missing">The NASA Ozone Watch series was not available at the last update.</p>'}<figcaption><b>{F()}</b> This year (blue; dashed = forecast) against the {esc(outl.get('vortex_u60_10', {}).get('climatology', '1979 onward'))} range and mean. <a class="mlink" href="#m-strat">Method</a> {SRC_("ozone")}</figcaption></figure>
</div>
<div class="two" style="margin-top:2.5rem;row-gap:2.5rem">
<figure><h3>Polar vortex size</h3>{ext("vortex_area", "Chart of Southern Hemisphere polar vortex area this year against the historical range")}<figcaption><b>{F()}</b> Vortex area at 450 K (about 18 km), this year against CPC's climatology. <a class="mlink" href="#m-strat">Method</a> {SRC_("cpcstrat", note=": chart as published")}</figcaption></figure>
<figure><h3>Wave forcing</h3>{ext("heat_flux", "Chart of eddy heat flux at 100 hPa, 45–75°S, this year against the mean and range")}<figcaption><b>{F()}</b> Eddy heat flux at 100 hPa, 45–75°S: more negative means more wave forcing ({cite("polvani")}). <a class="mlink" href="#m-strat">Method</a> {SRC_("cpcstrat", note=": chart as published")}</figcaption></figure>
<figure><h3>Polar stratospheric clouds</h3>{ext("psc_area", "Chart of the area cold enough for polar stratospheric clouds this year against the historical range")}<figcaption><b>{F()}</b> Area cold enough for polar stratospheric clouds, which drive ozone loss ({cite("solomon")}). <a class="mlink" href="#m-strat">Method</a> {SRC_("cpcstrat", note=": chart as published")}</figcaption></figure>
<figure><h3>Ozone hole</h3>{ext("ozone_hole", "Chart of the Antarctic ozone hole area this year against the last ten years")}<figcaption><b>{F()}</b> Area with total ozone below 220 Dobson units; August to December. <a class="mlink" href="#m-strat">Method</a> {SRC_("cpcstrat", note=": chart as published")}</figcaption></figure>
</div>
</section>

{rain_section()}
<section id="background">
<div class="sh"><h2><span class="num">08</span>Background</h2><p>How past seasons played out, what each driver typically brings, how each works, and what keeps SAM going.</p></div>
<div class="bg" id="history"><h3>How past seasons played out</h3><p class="hx-note">Rainfall as % departure from the 1991–2020 average (Bureau AGCD, 1950–2024; SAM from 1979). n = seasons; † = fewer than five, drawn paler. Hover a cell for its years. History, not a forecast. <a class="mlink" href="#m-history">Method</a></p>
{hist_panels()}
</div>

{impacts_block()}<div class="bg" id="bg-enso"><h3>ENSO</h3><p>El Niño weakens the trade winds and shifts tropical rain east, away from Australia; its influence varies by season and region ({cite("risbey")}).</p><figure><h3>How El Niño works</h3><div class="scrollx">{schematics.enso(classes['ENSO'])}</div><figcaption><b>{F()}</b> In El Niño the trades weaken, warm water and rising air shift east, and air sinks over Australia. <span class="src">Drawn for this page, after <a href="https://www.bom.gov.au/climate/enso/">the Bureau's explainer</a>.</span></figcaption></figure></div>
<div class="bg" id="bg-iod"><h3>Indian Ocean Dipole</h3><p>A positive IOD cools the eastern Indian Ocean and reduces winter–spring rain over southern Australia ({cite("risbey")}). South-eastern droughts have lacked negative IOD events ({cite("ummenhofer")}), and ENSO and the IOD interact ({cite("cai")}).</p><figure><h3>How the IOD works</h3><div class="scrollx">{schematics.iod(classes['IOD'])}</div><figcaption><b>{F()}</b> Positive IOD: cool water off Indonesia shifts rising air west, so less moisture reaches Australia. <span class="src">Drawn for this page, after <a href="https://doi.org/10.1038/43854">Saji et al. 1999</a>.</span></figcaption></figure></div>
<div class="bg" id="bg-sam"><h3>Southern Annular Mode</h3><p>Positive SAM brings more summer rain to the southern mainland east coast and less to western Tasmania, and less winter rain to the far south-west and south-east ({cite("hendon")}). El Niño tends to coincide with negative SAM in summer ({cite("lheureux")}); the spring vortex also feeds down to SAM ({cite("lim19")}).</p><figure><h3>How SAM works</h3><div class="scrollx">{schematics.sam(classes['SAM'])}</div><figcaption><b>{F()}</b> Positive SAM holds the westerlies near Antarctica; negative SAM brings fronts north toward Australia. <span class="src">Drawn for this page, after <a href="https://doi.org/10.1175/JCLI4134.1">Hendon et al. 2007</a>.</span></figcaption></figure></div>
<div class="bg" id="bg-mjo"><h3>Madden–Julian Oscillation</h3><p>An eastward-moving pulse of tropical cloud and rain that circles the globe in 30–60 days ({cite("wheeler")}).</p><figure><h3>Where the MJO is</h3><div class="scrollx">{schematics.mjo(mjo[-1]['phase'], mjo[-1]['amp'])}</div><figcaption><b>{F()}</b> In summer, phases 5–6 favour rain in northern Australia and phases 8, 1 and 2 suppress it ({cite("wheeler")}). <a class="mlink" href="#m-mjo">Method</a> <span class="src">Drawn for this page.</span></figcaption></figure></div>
<div class="bg" id="bg-strat"><h3>Stratospheric polar vortex</h3><p>The westerly vortex around Antarctica breaks down each spring. Weak spring vortices are followed by negative SAM and hot, dry extremes in eastern Australia ({cite("lim19")}); in winter its surface effect is usually small ({cite("lim25")}). The ozone hole forms inside it ({cite("solomon")}).</p><figure><h3>How the vortex links to the surface</h3><div class="scrollx">{schematics.stratosphere()}</div><figcaption><b>{F()}</b> Waves rising from below weaken the vortex; its strength and break-up date feed down to SAM over weeks (<a href="https://doi.org/10.1038/s41561-019-0456-x">Lim et al. 2019</a>).</figcaption></figure></div>
{ss_block()}</section>

<section id="methods">
<div class="sh"><h2><span class="num">09</span>Methods</h2><p>Everything behind the page, by topic. For Australian forecasts, use the <a href="https://www.bom.gov.au/climate/outlooks/">Bureau's</a>.</p></div>
<div class="mgrid">
<details id="m-indices"><summary>Indices, thresholds and base periods</summary><ul>
<li><b>ENSO.</b> Relative Niño 3.4 = S × (Niño 3.4 anomaly − 20°S–20°N tropical mean SST anomaly), with S per calendar month from ERSSTv6 (1950–2020), following <a href="https://doi.org/10.1175/JCLI-D-23-0406.1">L'Heureux et al. 2024</a> and <a href="https://doi.org/10.1088/1748-9326/abe9ed">van Oldenborgh et al. 2021</a>. The weekly index is computed here from NOAA OISST v2.1; the monthly RONI is NOAA CPC's. The traditional index is shown for comparison only: it is not relative to the warming tropics, so it overstates El Niño.</li>
<li><b>IOD.</b> Dipole Mode Index: 50–70°E, 10°S–10°N minus 90–110°E, 10°S–0 (<a href="https://doi.org/10.1038/43854">Saji et al. 1999</a>), weekly from OISST v2.1 and monthly from ERSSTv6. The Bureau declares an event only when values stay beyond ±0.4 °C; events usually start around May or June, peak between August and October and decay quickly once the monsoon arrives, around the end of spring (<a href="https://www.bom.gov.au/climate/iod/">Bureau of Meteorology</a>).</li>
<li><b>SAM.</b> NOAA CPC Antarctic Oscillation index, monthly.</li>
<li><b>Seas.</b> ERSSTv6 box means: Coral Sea 25–10°S, 147–160°E; Tasman Sea 45–30°S, 150–165°E; NW Australian seas 20–10°S, 110–130°E; SE Indian Ocean 35–20°S, 100–115°E; tropical mean 20°S–20°N.</li>
<li><b>Thresholds.</b> The Bureau's: ENSO ±0.8 °C, IOD ±0.4 °C, SAM ±1 (monthly), applied here to NOAA's indices; NOAA's own RONI threshold is ±0.5 °C. This page's own: SAM ±0.5 for three-month means; SOI ±1.0 std for "El Niño-like" and "La Niña-like"; seas "near normal" within ±0.25 °C; and the strength words moderate, strong and very strong at RONI +1.0, +1.5 and +2.0 °C, which follow the bins of CPC's strength table but are not an official NOAA scale.</li>
<li><b>Base periods and dates.</b> SST anomalies use 1991–2020. SOI and SAM are CPC's standardised indices, each on CPC's own base period. Weekly indices computed here end on Sunday; CPC's weekly traditional Niño 3.4 is dated Wednesday.</li>
<li><b>Out-of-date values.</b> Each value's age is checked against its source's usual lag (daily and weekly 14 days, monthly 65, RONI 110); older values are marked in the table and listed at the top.</li>
</ul></details>
<details id="m-weekly"><summary>Weekly and monthly ENSO indices</summary><ul>
<li>The relative index subtracts the 20°S–20°N mean anomaly and then rescales by S (about 1.2–1.4), so the gap between the relative and traditional lines in Fig. 3 is not simply the tropical-mean warming.</li>
<li>{wk_cmp or "Different SST analyses disagree by a few tenths of a degree in a strong event."} The Bureau's weekly index comes from its GAMSSA analysis; the values here come from NOAA data.</li>
</ul></details>
<details id="m-map"><summary>Reading the drivers map</summary><ul>
<li>Shading: 7-day mean sea surface temperature anomaly from NOAA OISST v2.1 against the 1991–2020 daily mean. It is the ordinary (traditional) anomaly, so it includes the tropics-wide warmth; the ENSO label gives the relative index.</li>
<li>Boxes: Niño 3.4 and the IOD's west and east poles (solid); the Coral, Tasman, north-west and south-east Indian Ocean sea boxes (monthly values). Dashed line: Darwin–Tahiti, the SOI pressure pair. MJO: oval at the current phase's longitude (dashed when weak). Arrows: the westerly belt, drawn further south when SAM is positive (position schematic; sign from the index).</li>
<li>Label colours: red warm or positive, blue cool or negative states, using the thresholds in the table. Coastlines come from OISST's 0.25° land mask.</li>
</ul></details>
<details id="m-plumes"><summary>Model plumes</summary><ul>
<li><b>NMME.</b> North American Multi-Model Ensemble Niño 3.4 forecasts, each model's ensemble mean, bias-corrected, as published by NOAA CPC. These are traditional anomalies, so they run about 1 °C above the relative index.</li>
<li><b>ECMWF SEAS5.</b> Relative Niño 3.4, monthly mean anomalies against the ERA5 1991–2020 climatology; each red line is one ensemble member, bias-corrected, and the blue dots are observed values (<a href="https://confluence.ecmwf.int/x/xZQlK">ECMWF's guide to the Niño plumes</a>). ECMWF computes it with its own data and baseline, so it can differ from the indices here by a few tenths of a degree. A new forecast starts on the 1st of each month. Chart © ECMWF, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, shown unchanged; fetched from ECMWF's open-charts API, whose default chart is this relative Niño 3.4 plume.</li>
<li><b>ECMWF SEAS5 IOD (Copernicus).</b> The Copernicus Climate Change Service's chart of ECMWF's contribution to its multi-system seasonal forecast: the Dipole Mode Index (western box 10°N–10°S, 50–70°E minus eastern box 0–10°S, 90–110°E) with each pole below, monthly anomalies against 1993–2016, one line per member, ERA5 dotted. Fetched each week from ECMWF's open-charts API and shown as published under the <a href="https://apps.ecmwf.int/datasets/licences/copernicus/">Licence to Use Copernicus Products</a>. SEAS5 has known low skill in the eastern pole (<a href="https://doi.org/10.5194/gmd-12-1087-2019">Johnson et al. 2019</a>).</li>
</ul></details>
<details id="m-outlook"><summary>NOAA's ENSO outlook</summary><ul>
<li>NOAA CPC's official ENSO probabilities and strength probabilities (RONI-based) are read from <a href="{esc(outl.get('enso_strengths', {}).get('url', '#'))}">CPC's tables</a>. Each band spans one strength category of RONI and is shaded by its chance; the grey band is neutral, ±0.5 °C. Nothing is interpolated between categories.</li>
<li>RONI peaks: NOAA can revise recent values for up to two months, and the top peaks sit within a few tenths of each other.</li>
</ul></details>
<details id="m-mjo"><summary>MJO</summary><ul>
<li>NOAA's real-time OLR MJO index (ROMI), plotted with PC2 on x and −PC1 on y to match RMM phases (<a href="https://doi.org/10.1175/MWR-D-13-00301.1">Kiladis et al. 2014</a>). The track covers the last 40 days; the open circle marks the start. Amplitude 1 or more = active.</li>
<li>ROMI phases correspond only approximately to the RMM phases used in the impact studies: <a href="https://doi.org/10.1175/2008JCLI2595.1">Wheeler et al. 2009</a>, <a href="https://doi.org/10.1175/JCLI-D-22-0357.1">Cowan et al. 2023</a>.</li>
</ul></details>
<details id="m-strat"><summary>Stratosphere</summary><ul>
<li><b>Vortex wind.</b> Zonal-mean zonal wind at 60°S, 10 hPa (about 30 km), the standard measure of the vortex's strength, from <a href="{esc(outl.get('vortex_u60_10', {}).get('page', 'https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html'))}">NASA Ozone Watch</a> (MERRA-2, then GEOS FP; dashed = GEOS FP forecast). Shading: minimum to maximum, 10th to 90th and 30th to 70th percentiles for each day; dashed grey = mean. Easterly winds at this level mark the final warming, which is usual by early December.</li>
<li><b>Vortex area.</b> On the 450 K surface (about 18 km), defined by CPC as the area poleward of the −32 PVU contour, against CPC's climatology (NCEP CFSR, as labelled on the chart). Above the shaded range late in spring = an unusually strong, long-lived vortex.</li>
<li><b>Heat flux.</b> Eddy heat flux v′T′ at 100 hPa, 45–75°S, 10-day mean: planetary-wave activity entering the stratosphere (<a href="https://doi.org/10.1175/1520-0442(2004)017%3C3548:UWAFAA%3E2.0.CO;2">Polvani and Waugh 2004</a>); in the Southern Hemisphere, more negative values mean more wave forcing.</li>
<li><b>Polar stratospheric clouds and ozone.</b> Area colder than −78 °C on the 450 K surface, where these clouds can form (<a href="https://doi.org/10.1029/1999RG900008">Solomon 1999</a>); ozone-hole area below 220 Dobson units from NOAA-20 OMPS, updated August to December. CPC charts are shown as published.</li>
</ul></details>
<details id="m-impacts"><summary>Typical impacts</summary><ul>
<li>Each cell restates one finding from a study or Bureau article read in full; claims that rest on an abstract alone were left out. Studies use different periods, indices and thresholds, so cells are not directly comparable.</li>
<li>Some cells rest on few events or short records: nine weak-vortex years since 1979 (Lim et al. 2019), a handful of observed strong El Niño–IOD seasons (Reddy et al. 2021, backed by a 28-member model ensemble) and ten years of fire-danger data (Taylor et al. 2023).</li>
<li>MJO cells use the RMM index (or, for cyclones, an older OLR-based one); this page tracks the MJO with ROMI, whose phases are close but not identical.</li>
<li>The marine-heatwave cells were checked against the authors' preprint of Gregory et al. 2024. The snow cells come from the Bureau's summary of its Spencers Creek analysis.</li>
<li>Left out: hail and severe thunderstorms, for want of a study linking them to these drivers that could be read in full; drought, which builds from the rainfall row over several seasons.</li>
</ul></details>
<details id="m-rain"><summary>Australian rainfall</summary><ul>
<li>The Bureau's rainfall maps are its published images, loaded from bom.gov.au by your browser when you open the page; this site does not download or store them. The buttons switch between the Bureau's map types and periods; where it publishes no map for a choice, the figure says so and shows this page's SILO map instead.</li>
<li>Monthly rainfall grids from <a href="https://www.longpaddock.qld.gov.au/silo/">SILO</a>, which the Queensland Government interpolates from Bureau of Meteorology station observations (and a few other providers) and publishes under CC BY 4.0. The Bureau's own gridded analysis (AGCD) is used for the history tables, but its public copy runs about a year behind, so it cannot show recent months.</li>
<li>The 0.05° grids are averaged into 0.25° cells. Regional values are area means over land, weighted by cos(latitude), for the same six regions as the history tables (approximations of the Bureau's regions).</li>
<li>Percentages are against the 1991–2020 mean for the same months. Deciles rank the total against the same months in every complete year since 1900 (lowest tenth = decile 1); "record" means below or above every earlier year. The Bureau ranks against the same record and uses the same decile words.</li>
<li>The latest month is the last complete calendar month. SILO revises recent months as late observations arrive, so values can shift slightly from week to week.</li>
</ul></details>
<details id="m-history"><summary>History composites</summary><ul>
<li>Seasonal rainfall from the Bureau of Meteorology's AGCD v1.0.3 (0.05°, sampled every 0.5°; CC BY-NC 4.0), 1950–2024, read from NCI's public THREDDS server; NCI's public copy is a fixed release ending in 2024. Values are the mean percent departure from each region's 1991–2020 seasonal average; tooltips give the share of seasons above the 1991–2020 median.</li>
<li>Each season is classified by its own values, not by an event definition, so the years differ from the Bureau's lists of El Niño and IOD events. ENSO: that season's RONI against ±0.8 °C (the Bureau's threshold applied to NOAA's index; NOAA's own is ±0.5 °C). IOD: the season's ERSSTv6 DMI against ±0.4 °C, shown for winter, spring and October–December only. October–December uses the October–December RONI, DMI and SAM means, labelled by calendar year. SAM: CPC's index averaged over the season, against ±0.5 (this page's choice; three-month means vary less than single months), from 1979. Single-driver rows use every season with that driver's state, whatever the others were doing.</li>
<li>"Now" marks the current state: the latest season's RONI, the latest month's DMI and the last three months' SAM.</li>
<li>Regions approximate the Bureau's: Northern / Southern Australia split at 26°S; South-eastern = south of 33.5°S and east of 135.5°E; South-western = south-west of a line from 30°S, 115°E; Tasmania.</li>
<li>The composites are simple averages with no significance test; † marks cells resting on fewer than five seasons. Read the drivers together: in spring ENSO and the IOD tend to occur together, and part of ENSO's effect on south-eastern Australia reaches it through the Indian Ocean (<a href="https://doi.org/10.1175/2011JCLI4129.1">Cai et al. 2011</a>). The averages include any long-term trend over 1950–2024.</li>
</ul></details>
<details id="m-samstrat"><summary>SAM and the stratosphere</summary><ul>
<li>Spring vortex: the October–November mean of the daily zonal-mean zonal wind at 60°S, 10 hPa from <a href="https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html">NASA Ozone Watch</a> (MERRA-2, analysed days only; 61 days a year), as an anomaly from its {esc(SS["clim_period"]) if SS else "1991–2020"} mean ({SS["clim_octnov"] if SS else ""} m/s). SAM: NOAA CPC's monthly AAO index; Dec–Feb is the mean of December and the following January and February.</li>
<li>Correlations are Pearson r across years since 1980 (n in each tooltip), with two-sided p; the dashed lines mark 95% significance for that n. Detrended values remove a linear trend from both series first, because the ozone hole strengthened the spring vortex and pushed summer SAM positive over the same decades. October and November SAM overlap the months the vortex is averaged over, so they show co-variation, not lead.</li>
<li>Correlation is not a forecast: a {SS["djf"]["r"] if SS else ""} correlation leaves most of the year-to-year variation in summer SAM unexplained. SAM's month-to-month persistence uses CPC's index from 1979.</li>
<li>Published support: vortex anomalies precede same-sign SAM anomalies lasting more than two months (<a href="https://doi.org/10.1175/JAS-3321.1">Thompson et al. 2005</a>); weak spring vortices are followed by negative SAM and hot, dry extremes in eastern Australia (<a href="https://doi.org/10.1038/s41561-019-0456-x">Lim et al. 2019</a>).</li>
</ul></details>
<details id="m-sources"><summary>Data, sources and outlooks</summary><ul>
<li>NOAA CPC's MJO time–longitude charts are shown as published, fetched each week.</li>
<li>Maps are drawn each week from NOAA OISST v2.1 (7-day mean SST anomaly) and GPCP v2.3 (tropical rainfall, 2.5° grid), against 1991–2020.</li>
<li>All data files behind this page: <a href="data/">data/</a>. Every file carries the code that made it. Code: <a href="https://github.com/samuelmarcus-cell/aus-climate-drivers">GitHub</a> (MIT); each data source keeps its own terms, listed in the README.</li>
<li>Official outlooks: <a href="https://www.bom.gov.au/climate/enso/">Bureau of Meteorology climate driver update</a> and <a href="https://www.bom.gov.au/climate/outlooks/">long-range forecast</a> (ACCESS-S); <a href="https://www.ecmwf.int/node/37665">ECMWF SEAS5 Niño plumes</a>; <a href="https://www.metoffice.gov.uk/research/climate/seasonal-to-decadal/gpc-outlooks">Met Office long-range outlooks</a>; <a href="https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/">NOAA CPC ENSO discussion</a>; <a href="https://wmo.int/resources/publication-series/global-seasonal-climate-updates">WMO Global Seasonal Climate Update</a>.</li>
</ul></details>
<details id="m-gaps"><summary>Known gaps</summary><ul>
<li>The subtropical ridge and atmospheric blocking (the blocking index at 140°E, <a href="https://doi.org/10.1175/MWR-D-13-00040.1">Pook et al. 2013</a>) are not shown. Their source, NOAA's NCEP/NCAR Reanalysis 1, ended in March 2026 when NCEP replaced CDAS with CORe, and CORe is not yet on a server this pipeline can read.</li>
<li>SAM is a monthly mean. SAM varies over days to weeks, so this week's value can differ (check the Bureau's daily index). CPC's index was computed from the CDAS reanalysis, which NOAA ended in March 2026, so values since then may come from a different analysis: see <a href="https://www.cpc.ncep.noaa.gov/products/precip/CWlink/daily_ao_index/aao/aao.shtml">CPC's page</a>.</li>
<li>The Bureau's own weekly driver indices (relative Niño 3.4, DMI, daily SAM) and its ACCESS-S outlooks are not shown: bom.gov.au refuses automated requests, and the long-range forecast grids on the Bureau's public FTP server stopped updating in 2017. The one exception is the monthly Troup SOI, read from the Bureau's FTP server when available. The other values come from NOAA data and can differ from the Bureau's by a few tenths of a degree.</li>
<li>The Bureau's current rainfall and temperature maps are not shown: its website's robots.txt does not allow automated downloads, and the maps on its anonymous FTP server are no longer updated (the national deficiency map there is from 2015). See the Bureau's <a href="https://www.bom.gov.au/climate/maps/">maps of recent conditions</a>.</li>
<li>The history tables use the Bureau's AGCD, whose public copy on NCI ends in 2024, so recent seasons are not yet in them.</li>
</ul></details>
</div>
</section>
</main>
<footer><span>Independent summary; not a Bureau of Meteorology or NOAA product. Sources: NOAA CPC (RONI, ENSO outlook, NMME, relative and traditional Niño 3.4, SOI, SAM, MJO and stratosphere charts); NOAA PSL (ERSSTv6, OISST v2.1, ROMI, GPCP v2.3); Bureau of Meteorology (AGCD via NCI, CC BY-NC 4.0{"; Troup SOI" if has_bomsoi else ""}); NASA (Ozone Watch); ECMWF (SEAS5 Niño plume, CC BY 4.0); Copernicus Climate Change Service (SEAS5 IOD plume, generated using Copernicus Climate Change Service information); SILO, Queensland Government (recent rainfall, from Bureau of Meteorology observations, CC BY 4.0). Diagrams drawn for this page. Prepared with the help of Claude Opus 5.5 (Anthropic); it may contain mistakes. Type: Public Sans (SIL OFL).</span><span>Built {built} · <a href="data/">Data files</a> · <a href="https://github.com/samuelmarcus-cell/aus-climate-drivers">Code</a></span></footer>
<div id="tip" hidden></div>
<a class="totop" href="#top" hidden>↑ Top</a>
<script>{TIP_JS}</script>
<script>(()=>{{const im=document.getElementById('bom-img');if(!im)return;const miss=document.getElementById('bom-miss'),a=document.getElementById('bom-a');const st={{type:'decile',period:'3month'}};const names={{decile:'deciles',percent:'% of average',anomaly:'difference from average',totals:'totals'}};const set=()=>{{im.hidden=false;miss.hidden=true;im.src=`https://www.bom.gov.au/web03/ncc/www/awap/rainfall/${{st.type}}/${{st.period}}/colour/latest.gif`;im.alt=`Bureau of Meteorology rainfall map: ${{names[st.type]}}, ${{st.period}}`;}};const fail=()=>{{im.hidden=true;miss.hidden=false;}};im.addEventListener('error',fail);if(im.complete&&im.naturalWidth===0&&im.getAttribute('loading')!=='lazy')fail();im.loading='eager';if(im.complete&&im.naturalWidth===0)im.src=im.src;document.querySelectorAll('.bseg button').forEach(b=>b.addEventListener('click',()=>{{st[b.dataset.k]=b.dataset.v;b.parentNode.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));set();}}));}})();
</script>
</body>
</html>
"""

with open(os.path.join(OUT, "index.html"), "w") as f:
    f.write(page)
for sub in ("maps", "external"):                  # map and chart images made by maps.py and outlooks.py
    if os.path.isdir(os.path.join(DATA, sub)):
        shutil.copytree(os.path.join(DATA, sub), os.path.join(OUT, sub), dirs_exist_ok=True)
os.makedirs(os.path.join(OUT, "fonts"), exist_ok=True)
for fn in os.listdir(os.path.join(HERE, "fonts")):
    shutil.copy(os.path.join(HERE, "fonts", fn), os.path.join(OUT, "fonts", fn))
for fn in os.listdir(DATA):
    if fn.endswith(".json"):
        shutil.copy(os.path.join(DATA, fn), os.path.join(OUT, "data", fn))
with open(os.path.join(OUT, "data", "index.html"), "w") as f:
    f.write("<!doctype html><meta charset='utf-8'><title>Data files</title><ul>"
            + "".join(f'<li><a href="{fn}">{fn}</a></li>' for fn in sorted(os.listdir(DATA)) if fn.endswith(".json")) + "</ul>")
print("wrote", os.path.join(OUT, "index.html"))
