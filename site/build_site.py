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

DATA = sys.argv[1] if len(sys.argv) > 1 else "dashboard_data"
OUT = sys.argv[2] if len(sys.argv) > 2 else "_site"
HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(OUT, "data"), exist_ok=True)

# Colour: one diverging ramp for anomalies (ColorBrewer RdBu), and the brown-green
# ramp (BrBG) for rainfall, the convention Australian rainfall maps use.
RDBU = ["#2166AC", "#92C5DE", "#F7F7F7", "#F4A582", "#B2182B"]
BRBG = ["#6F3F06", "#DFC27D", "#F5F5F5", "#80CDC1", "#01665E"]
INK, INK2, RULE, GRID = "#14171A", "#50565E", "#D5D8DC", "#E7E9EC"
WARM_T, COOL_T = "#A3202D", "#1C5494"        # ramp ends, darkened for text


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
rain = load("rain_recent")
temp = load("temp_recent")
comp = {r["key"]: r for r in load("rain_composites")}
classes = {r["driver"]: r["class"] for r in load("current_classes")}
seas = load("seas_monthly")
ipo = load("ipo_tpi")
conv = load("convergence_zones")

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
                  f" since 1950 on that index, behind {top['event']} ({fmt_signed(top['peak_roni'])} °C), and the event may still strengthen.")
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
        f"(week ending {nice_date(n34['as_of'])}), and NOAA's three-month RONI is {fmt_signed(rv)} °C ({roni_now['season']} {roni_now['year']})."
        + record_txt
        + f" The Indian Ocean Dipole index is {fmt_signed(dmiw['value'])} °C, and the Southern Annular Mode averaged {fmt_signed(samr['value'])} in "
        + month_name(samr["as_of"], "%B") + ".")

data_to = nice_date(max([n34["as_of"], dmiw["as_of"], mjor["as_of"]]))


# ---------------------------------------------------------------------------
# Fig. 1: every driver on one monthly time axis (last 36 months)
# ---------------------------------------------------------------------------
def series(rows, key, date="date"):
    return {r[date][:7]: r[key] for r in rows if r.get(key) is not None}


THRESH = {"Relative Niño 3.4": 0.8, "Dipole Mode Index": 0.4}   # BoM event thresholds, marked in Fig. 1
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
    ("Tropics", "SPCZ latitude", series(conv, "spcz_anom"), 1, "°"),
    ("Tropics", "ITCZ / monsoon latitude", series(conv, "itcz_anom"), 1, "°"),
    ("Decadal", "IPO tripole index", series(ipo, "tpi"), 2, "°C"),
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


ncol = len(MONTHS)
mx = [f'<div class="mx" role="table" aria-label="Monthly anomalies of each driver over the last 36 months" '
      f'style="grid-template-columns:var(--mxlab) repeat({ncol},minmax(0,1fr)) 6.5rem">']
# header: years over the January column, then month initials
mx.append('<div class="mx-h" role="row"><span role="columnheader"></span>')
for k, mo in enumerate(MONTHS):
    yr = mo[:4] if (mo.endswith("-01") or (k == 0 and int(mo[5:]) <= 9)) else ""
    mid = f'<i class="mx-mid">{mo[:4]}</i>' if mo.endswith("-07") else ""
    mx.append(f'<span class="mx-yr" role="columnheader">{yr}{mid}</span>')
mx.append(f'<span class="mx-yr mx-now" role="columnheader">{month_name(last_month + "-15", "%b %Y")}</span></div>')
mx.append('<div class="mx-h mx-mo" aria-hidden="true"><span></span>'
          + "".join(f'<span>{"JFMAMJJASOND"[int(mo[5:]) - 1]}</span>' for mo in MONTHS) + "<span></span></div>")
prev_group = None
for group, label, s, nd, unit in MATRIX:
    scale = 2.2 * sd(list(s.values()))          # colour saturates at 2.2 standard deviations
    first = group != prev_group
    prev_group = group
    mx.append(f'<div class="mx-r{" mx-first" if first else ""}" role="row">'
              f'<span class="mx-l" role="rowheader"><span class="mx-g">{esc(group) if first else ""}</span>{esc(label)}</span>')
    for mo in MONTHS:
        v = s.get(mo)
        bg, _ = ramp(v, scale)
        tip = f"{label}, {month_name(mo + '-15', '%b %Y')}: {fmt_signed(v, nd)} {unit}" if v is not None else f"{label}, {month_name(mo + '-15', '%b %Y')}: no data"
        cls = "mx-c" + (" jan" if mo.endswith("-01") else "") + (" over" if v is not None and label in THRESH and abs(v) >= THRESH[label] else "")
        mx.append(f'<span role="cell" class="{cls}" style="background:{bg}" title="{esc(tip)}"></span>')
    lm = max(s)
    lv = s[lm]
    mx.append(f'<span role="cell" class="mx-v" title="{esc(month_name(lm + "-15", "%b %Y"))}">'
              f'<b style="color:{sign_text(lv)}">{fmt_signed(lv, nd)}</b><small>{esc(unit)}'
              f'{"" if lm == last_month else " · " + month_name(lm + "-15", "%b")}</small></span></div>')
mx.append("</div>")
ramp_key = ("".join(f'<span style="background:{ramp(v, 1)[0]}"></span>' for v in [-1 + k / 10 for k in range(21)]))


# ---------------------------------------------------------------------------
# Detail charts: plain SVG line/bar charts with axes
# ---------------------------------------------------------------------------
def chart(W, H, ylo, yhi, yticks, xlabels, layers, band=None, label="", ylab="", right_axis=False):
    """layers: list of ('line'|'area'|'bars', values, options). xlabels: (fraction 0-1, text)."""
    L, R, T, B = 34, (30 if right_axis else 6), 18, 20
    pw, ph = W - L - R, H - T - B
    Y = lambda v: T + (yhi - v) / (yhi - ylo) * ph
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}" class="ch">']
    if band:
        out.append(f'<rect x="{L}" y="{Y(band):.1f}" width="{pw}" height="{Y(-band) - Y(band):.1f}" class="band"/>')
    for t in yticks:
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"zero" if t == 0 else "gl"}"/>'
                   f'<text x="{L - 5}" y="{Y(t) + 3.5:.1f}" class="yt">{fmt_signed(t, 1 if any(abs(x) % 1 for x in yticks) else 0)}</text>'
                   + (f'<text x="{W - R + 5}" y="{Y(t) + 3.5:.1f}" class="yt" text-anchor="start" style="text-anchor:start">{fmt_signed(t, 0)}</text>' if right_axis else ""))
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
                out.append(f'<rect x="{L + i * bw + bw * 0.12:.1f}" y="{y0:.1f}" width="{bw * 0.76:.1f}" height="{max(y1 - y0, .5):.1f}" '
                           f'fill="{RDBU[4] if v > 0 else RDBU[0]}"/>')
    if ylab:
        out.append(f'<text x="{L - 5}" y="9" class="yl">{esc(ylab)}</text>'
                   + (f'<text x="{W - R + 5}" y="9" class="yl" style="text-anchor:start">{esc(ylab)}</text>' if right_axis else ""))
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
fig_enso = chart(380, 190, lo2, hi2, list(range(lo2, hi2 + 1)), x_dates([r["date"] for r in relw], every_months=3, fmt="%b %y"),
                 [("line", wk_t, {"stroke": INK2, "w": 1.2, "dash": "3 3"}), ("line", wk, {"stroke": RDBU[4], "w": 2})],
                 band=0.8, label="Weekly relative and traditional Niño 3.4, last 52 weeks", ylab="°C")
# Fig. 3: weekly DMI
dv = [r["dmi"] for r in dmi_w]
lim3 = max(1.0, math.ceil(max(abs(v) for v in dv) * 2 + 0.5) / 2)
fig_dmi = chart(380, 190, -lim3, lim3, [k / 2 for k in range(int(-lim3 * 2), int(lim3 * 2) + 1)],
                x_dates([r["date"] for r in dmi_w], every_months=3, fmt="%b %y"),
                [("line", dv, {"stroke": INK, "w": 1.8})], band=0.4, label="Weekly Dipole Mode Index, last 52 weeks", ylab="°C")
# Fig. 5: RONI since 1950
rr = [r["roni"] for r in roni]
fig_roni = chart(780, 200, -2.5, 3, [-2, -1, 0, 1, 2, 3],
                 [(i / (len(roni) - 1), str(r["year"])) for i, r in enumerate(roni) if r["season"] == "DJF" and r["year"] % 10 == 0],
                 [("area", rr, {})], band=0.5, label="Relative Oceanic Niño Index since 1950", ylab="°C", right_axis=True)
peak_list = "; ".join(f"{p['event']} {fmt_signed(p['peak_roni'])}" + " (so far)" * bool(p["current"]) for p in peaks[:5])
# Fig. 6: SAM, last 36 months
s36 = sam[-36:]
fig_sam = chart(380, 190, -3, 3, [-3, -2, -1, 0, 1, 2, 3], x_dates([r["date"] for r in s36], every_months=6, fmt="%b %y"),
                [("bars", [r["sam"] for r in s36], {})], label="Monthly Southern Annular Mode, last 36 months", ylab="std")
# Fig. 7: IPO since 1950, monthly and 13-year mean
ip = [r for r in ipo if r["date"] >= "1950-01"]
fig_ipo = chart(780, 200, -2, 2, [-2, -1, 0, 1, 2],
                [(i / (len(ip) - 1), r["date"][:4]) for i, r in enumerate(ip) if r["date"][5:7] == "01" and int(r["date"][:4]) % 10 == 0],
                [("line", [r["tpi"] for r in ip], {"stroke": "#B9BEC4", "w": 0.7}),
                 ("line", [r["tpi_13yr"] for r in ip], {"stroke": INK, "w": 2})],
                label="IPO tripole index since 1950, monthly and 13-year mean", ylab="°C", right_axis=True)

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
                 f'<rect x="{min(cx, cx + w):.1f}" y="{yy}" width="{abs(w):.1f}" height="16" fill="{RDBU[4] if r["value"] > 0 else RDBU[0]}"/>'
                 f'<text x="{cx + w + (4 if w >= 0 else -4):.1f}" y="{yy + 12}" text-anchor="{"start" if w >= 0 else "end"}" class="bv">{fmt_signed(r["value"])}</text>')
bars8.append("</svg>")
fig_sst = "".join(bars8)

# Fig. 4: MJO phase diagram (RMM convention; SVG y points down, so flip the y component)
track = [(r["rmm1"], -r["rmm2"]) for r in mjo[-40:]]
Rr = max(3, math.ceil(max(max(abs(a), abs(b)) for a, b in track) + 0.3))
phase_pos = [(1, -0.86, 0.42), (2, -0.42, 0.88), (3, 0.42, 0.88), (4, 0.86, 0.42), (5, 0.86, -0.36), (6, 0.42, -0.82), (7, -0.42, -0.82), (8, -0.86, -0.36)]
segs = []
for i in range(1, len(track)):
    (a, b), (c, d) = track[i - 1], track[i]
    segs.append(f'<line x1="{a:.3f}" y1="{b:.3f}" x2="{c:.3f}" y2="{d:.3f}" stroke="{INK}" stroke-opacity="{0.18 + 0.82 * i / (len(track) - 1):.2f}" '
                f'stroke-width=".045" stroke-linecap="round"/>')
fig_mjo = (f'<svg viewBox="{-Rr - .55} {-Rr - .55} {2 * Rr + 1.1} {2 * Rr + 1.1}" role="img" class="ch mjo" '
           f'aria-label="MJO phase diagram of the last 40 days, now in phase {mjo[-1]["phase"]}, amplitude {mjo[-1]["amp"]:.2f}">'
           f'<rect x="{-Rr}" y="{-Rr}" width="{2 * Rr}" height="{2 * Rr}" fill="none" stroke="{RULE}" stroke-width=".02"/>'
           + "".join(f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="{GRID}" stroke-width=".02"/>'
                     for a, b, c, d in [(-Rr, 0, Rr, 0), (0, -Rr, 0, Rr), (-Rr, -Rr, Rr, Rr), (-Rr, Rr, Rr, -Rr)])
           + f'<circle cx="0" cy="0" r="1" fill="#F4F5F6" stroke="{RULE}" stroke-width=".025"/>'
           + "".join(segs)
           + f'<circle cx="{track[0][0]:.3f}" cy="{track[0][1]:.3f}" r=".09" fill="#fff" stroke="{INK2}" stroke-width=".03"/>'
           + f'<circle cx="{track[-1][0]:.3f}" cy="{track[-1][1]:.3f}" r=".15" fill="{RDBU[4]}"/>'
           + "".join(f'<text x="{x * Rr:.2f}" y="{y * Rr:.2f}" font-size="{Rr * .1:.2f}" fill="{INK2}" text-anchor="middle">{p}</text>' for p, x, y in phase_pos)
           + f'<text x="0" y="{Rr + .38:.2f}" font-size="{Rr * .085:.2f}" fill="{INK2}" text-anchor="middle">Indian Ocean</text>'
           + f'<text x="0" y="{-Rr - .18:.2f}" font-size="{Rr * .085:.2f}" fill="{INK2}" text-anchor="middle">Western Pacific</text>'
           + f'<text x="{Rr + .2:.2f}" y="0" font-size="{Rr * .085:.2f}" fill="{INK2}" text-anchor="middle" transform="rotate(90 {Rr + .2:.2f} 0)">Maritime Continent</text>'
           + f'<text x="{-Rr - .2:.2f}" y="0" font-size="{Rr * .085:.2f}" fill="{INK2}" text-anchor="middle" transform="rotate(-90 {-Rr - .2:.2f} 0)">W. Hemisphere, Africa</text>'
           + "</svg>")

# ---------------------------------------------------------------------------
# This week's table
# ---------------------------------------------------------------------------
GROUP_NAME = {"ENSO": "ENSO", "IOD": "Indian Ocean Dipole", "SAM": "Southern Annular Mode", "MJO": "Madden–Julian Oscillation",
              "Seas": "Seas around Australia", "IPO": "Interdecadal Pacific Osc.", "SPCZ": "South Pacific Convergence Zone",
              "ITCZ": "ITCZ / monsoon trough"}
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
        trows.append(
            f'<tr{" class=gstart" if k == 0 else ""}>'
            + (f'<th scope="rowgroup" rowspan="{len(rows)}">{esc(GROUP_NAME.get(drv, drv))}</th>' if k == 0 else "")
            + f'<td class="ix">{esc(r["index"])}</td>'
            f'<td class="num"><b>{val_txt}</b></td>'
            f'<td class="u">{esc(unit)}</td>'
            f'<td class="d">{esc(nice_date(r["as_of"]) if r["as_of"][8:10] != "15" else month_name(r["as_of"], "%b %Y"))}</td>'
            f'<td class="st" style="color:{state_col}">{esc(r["state"])}</td>'
            f'<td class="num chg">{chg}</td>'
            f'<td class="nt">{esc(r.get("note") or "")}</td></tr>')
table_html = ('<table class="tw"><thead><tr><th scope="col">Driver</th><th scope="col">Index</th><th scope="col" class="num">Value</th>'
              '<th scope="col">Unit</th><th scope="col">For</th><th scope="col">State</th><th scope="col" class="num">Change</th>'
              '<th scope="col">Threshold and notes</th></tr></thead><tbody>' + "".join(trows) + "</tbody></table>")


# ---------------------------------------------------------------------------
# Australian rainfall and temperature, region x month (same strip grammar)
# ---------------------------------------------------------------------------
def region_grid(rows, key, nd, scale, stops, label, fmt_tip):
    months = sorted({r["date"] for r in rows})[-12:]
    regions = list(dict.fromkeys(r["region"] for r in rows))
    cell = {(r["region"], r["date"]): r for r in rows}
    g = [f'<div class="rg" role="table" aria-label="{esc(label)}"><div class="rg-h" role="row"><span></span>']
    g += [f'<span role="columnheader">{month_name(mo, "%b")}{"<br>" + mo[:4] if mo[5:7] == "01" or i == 0 else "<br>&nbsp;"}</span>'
          for i, mo in enumerate(months)]
    g.append("</div>")
    for reg in regions:
        g.append(f'<div class="rg-r" role="row"><span class="rg-l" role="rowheader">{esc(reg.replace(" Australia", ""))}</span>')
        for mo in months:
            r = cell.get((reg, mo))
            v = r[key] if r else None
            bg, fg = ramp(v, scale, stops)
            g.append(f'<span role="cell" style="background:{bg};color:{fg}" title="{esc(fmt_tip(reg, mo, r))}">'
                     f'{fmt_signed(v, nd) if v is not None else "–"}</span>')
        g.append("</div>")
    g.append("</div>")
    return "".join(g), months


rain_grid, rmonths = region_grid(rain, "anom_pct", 0, 60, BRBG, "Rainfall, percent above or below the 1991–2020 mean, by region and month",
                                 lambda reg, mo, r: f"{reg}, {month_name(mo)}: {r['rain_mm']:.0f} mm, {fmt_signed(r['anom_pct'], 0)}%" if r else "")
temp_grid, tmonths = region_grid(temp, "anom_c", 1, 2.5, RDBU, "Mean air temperature anomaly, °C from the 1991–2020 mean, by region and month",
                                 lambda reg, mo, r: f"{reg}, {month_name(mo)}: {fmt_signed(r['anom_c'], 1)} °C" if r else "")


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
            h.append(f'<td class="{"now" if now else ""}" style="background:{bg};color:{fg}" title="{esc(r["years"] if r else "")}">'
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
    return f"{label.capitalize()} with {combo} averaged {abs(r['anom_pct']):.0f}% {word} normal across {r['n']} years."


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
html{scroll-padding-top:3.5rem;scrollbar-color:#B9BEC4 transparent}
body{margin:0;background:#fff;color:var(--ink);font:400 14px/1.5 "Public Sans",system-ui,sans-serif;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
::selection{background:#F4A582;color:var(--ink)}
a{color:inherit;text-decoration:underline;text-decoration-color:#AEB3B9;text-underline-offset:.18em;text-decoration-thickness:1px}
a:hover{text-decoration-color:var(--ink)}
a:focus-visible,summary:focus-visible{outline:2px solid var(--cool);outline-offset:2px;border-radius:1px}
h1,h2,h3{margin:0;font-weight:600;letter-spacing:-.011em}
p{margin:0}
.bar{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.96);border-bottom:1px solid var(--rule)}
.bar-in{max-width:1320px;margin:0 auto;padding:0 var(--pad);height:2.75rem;display:flex;align-items:center;gap:1.5rem}
.bar b{font-weight:600}
.bar .when{color:var(--ink2)}
.bar nav{margin-left:auto;display:flex;gap:1.25rem}
.bar nav a{text-decoration:none;color:var(--ink2)}
.bar nav a:hover{color:var(--ink)}
main{max-width:1320px;margin:0 auto;padding:0 var(--pad)}
section{padding:2.75rem 0 3rem;border-top:1px solid var(--rule)}
section:first-child{border-top:0;padding-top:2rem}
.sh{display:grid;grid-template-columns:var(--lab) 1fr;gap:0 1.5rem;align-items:baseline;margin-bottom:1.5rem}
.sh h2{font-size:1.125rem}
.sh p{color:var(--ink2);max-width:78ch}
.now-top{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:2.5rem;align-items:end;margin-bottom:2rem}
h1{font-size:2rem;line-height:1.15;letter-spacing:-.02em;max-width:22ch;text-wrap:balance}
.lede{color:var(--ink2);font-size:.9375rem;max-width:62ch}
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
figcaption,.cap{font-size:.78125rem;color:var(--ink2);line-height:1.5;margin-top:.625rem;max-width:80ch}
figcaption b,.cap b{color:var(--ink);font-weight:600}
figure{margin:0;min-width:0}
.tw{width:100%;border-collapse:collapse;font-size:.8125rem}
.tw th,.tw td{text-align:left;padding:.4375rem .75rem .4375rem 0;border-bottom:1px solid var(--grid);vertical-align:baseline}
.tw thead th{font-weight:500;color:var(--ink2);font-size:.75rem;border-bottom:1px solid var(--ink)}
.tw tbody th{font-weight:600;vertical-align:top;width:12rem}
.tw tr.gstart>*{border-top:1px solid var(--rule)}
.tw .num{text-align:right;white-space:nowrap}
.tw .num b{font-weight:600}
.tw .u,.tw .d,.tw .per{color:var(--ink2);white-space:nowrap}
.tw .nt{color:var(--ink2);max-width:46ch}
.figs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:2.5rem 2.5rem;margin-top:2.75rem}
.figs .w2{grid-column:span 2}
.figs h3{font-size:.875rem;margin-bottom:.5rem}
svg.ch{width:100%;height:auto;display:block;overflow:visible;font-family:"Public Sans",system-ui,sans-serif}
svg.ch .gl{stroke:var(--grid);stroke-width:1}
svg.ch .zero{stroke:#8E959D;stroke-width:1}
svg.ch .tk{stroke:#8E959D}
svg.ch .band{fill:#EEF0F2}
svg.ch .yt{font-size:10px;fill:var(--ink2);text-anchor:end}
svg.ch .xt{font-size:10px;fill:var(--ink2)}
svg.ch .yl{font-size:10px;fill:var(--ink2);text-anchor:end}
svg.ch .bl{font-size:11px;fill:var(--ink)}
svg.ch .bv{font-size:11px;fill:var(--ink);font-weight:600}
svg.mjo{max-width:250px;margin:0 auto}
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
footer{max-width:1320px;margin:0 auto;padding:1.25rem var(--pad) 2.5rem;border-top:1px solid var(--ink);display:flex;flex-wrap:wrap;gap:.5rem 2rem;justify-content:space-between;font-size:.75rem;color:var(--ink2)}
.scrollx{overflow-x:auto}
@media (max-width:1100px){.figs{grid-template-columns:repeat(2,minmax(0,1fr))}.ref{grid-template-columns:1fr 1fr}.ref>div:first-child{grid-column:span 2}}
@media (max-width:860px){
  :root{--lab:10rem;--mxlab:10.5rem}
  .key span:last-child{display:none}
  .tw tbody th{width:8rem}
  .now-top,.two,.hist-note{grid-template-columns:1fr;gap:1.25rem}
  .sh{grid-template-columns:1fr}
  .mx{min-width:44rem}
  .mx-mid{display:inline}
  .mx-l,.mx-h>span:first-child,.mx-mo>span:first-child{position:sticky;left:0;z-index:1;background:#fff}
  .mx-l{font-size:.75rem;white-space:normal;line-height:1.1}
  .mx-g{display:none}
  .figs{grid-template-columns:1fr}.figs .w2{grid-column:auto}
  .ref{grid-template-columns:1fr}.ref>div:first-child{grid-column:auto}
  .bar-in{height:auto;flex-wrap:wrap;gap:.125rem 1rem;padding-top:.5rem;padding-bottom:.5rem}
  .bar nav{margin-left:0;width:100%;gap:1rem;overflow-x:auto;white-space:nowrap;scrollbar-width:none}
  .figs .w2 svg{min-width:40rem}
  .tw,.tw tbody,.tw tr{display:block}.tw thead{display:none}
  .tw tr{display:grid;grid-template-columns:1fr auto auto;column-gap:.5rem;padding:.5rem 0;border-bottom:1px solid var(--grid)}
  .tw th,.tw td{border:0;padding:0}
  .tw tr.gstart>*{border-top:0}.tw tr.gstart{border-top:1px solid var(--ink);margin-top:.75rem}
  .tw tbody th{grid-column:1/-1;width:auto;padding-bottom:.25rem}
  .tw .d,.tw .st,.tw .chg{font-size:.75rem;text-align:left}
  .tw .d{grid-column:1}.tw .st{grid-column:2/-1;text-align:right}
  .tw .chg{grid-column:1/-1}
  .tw .nt{grid-column:1/-1;font-size:.75rem;max-width:none}

  h1{font-size:1.625rem}
}
"""

built = dt.datetime.now(dt.timezone.utc).strftime("%-d %b %Y, %H:%M UTC")
last_lbl = month_name(last_month + "-15", "%B %Y")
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
<header class="bar"><div class="bar-in">
<b>Australian climate drivers</b><span class="when">Observed, data to {data_to}</span>
<nav aria-label="Sections"><a href="#drivers">This week</a><a href="#detail">Detail</a><a href="#australia">Rain and temperature</a><a href="#history">History</a><a href="#methods">Outlooks and methods</a></nav>
</div></header>
<main>

<section id="now">
<div class="now-top"><div><p class="reading"><b style="color:{sign_text(n34['value'])}">{fmt_signed(n34['value'], 2)} °C</b> relative Niño 3.4, week ending {nice_date(n34['as_of'])}<span>{fmt_signed(n34['change'], 2)} °C in four weeks · BoM El Niño threshold +0.8 °C · line in Fig. 2</span></p><h1>{esc(head)}</h1></div><p class="lede">{esc(lede)}</p></div>
<figure>
<div class="scrollx toend">{''.join(mx)}</div>
<div class="key"><span>Below normal</span><span class="ramp" aria-hidden="true">{ramp_key}</span><span>Above normal</span><span>· colour saturates at 2.2 standard deviations of each index</span></div>
<figcaption><b>Fig. 1.</b> Each index's monthly anomaly over the 36 months to {last_lbl}, coloured by its own standard deviation so rows compare. Right column: latest value in the index's units (month noted when older). The SOI is negative during El Niño. SPCZ and ITCZ rows: degrees of latitude, positive = north of normal. Anomalies against 1991–2020; SAM and SOI are NOAA CPC's standardised indices. Underlined cells are beyond the Bureau's event thresholds (Niño 3.4 ±0.8 °C, DMI ±0.4 °C); a hairline marks each January. Hover a cell for its value.</figcaption>
</figure>
</section>

<section id="drivers">
<div class="sh"><h2>This week</h2><p>Latest value of every index, with the agency thresholds used to name its state. Weekly indices end on Sunday.</p></div>
<div class="scrollx">{table_html}</div>
</section>

<section id="detail">
<div class="sh"><h2>Detail</h2><p>The same indices over their natural time scales. Shaded bands mark the event thresholds.</p></div>
<div class="figs">
<figure><h3>ENSO, weekly</h3>{fig_enso}<figcaption><b>Fig. 2.</b> Relative Niño 3.4 (red) and the traditional index (dashed), last 52 weeks, from NOAA OISST v2.1. Band: BoM's ±0.8 °C. The gap between the lines is the tropics-wide warming the relative index removes.</figcaption></figure>
<figure><h3>Indian Ocean Dipole, weekly</h3>{fig_dmi}<figcaption><b>Fig. 3.</b> Dipole Mode Index, last 52 weeks, OISST v2.1. Band: BoM's ±0.4 °C. {esc(dmiw['note'])}.</figcaption></figure>
<figure><h3>MJO, last 40 days</h3>{fig_mjo}<figcaption><b>Fig. 4.</b> NOAA ROMI phase space; the track darkens toward {nice_date(mjo[-1]['date'])} (red dot), open circle = 40 days earlier. Inside the circle = weak. Now phase {mjo[-1]['phase']}, amplitude {mjo[-1]['amp']:.2f}. In summer, active phases 5–6 raise the chance of above-median weekly rain across northern Australia; phases 8, 1 and 2 lower it.</figcaption></figure>
<figure class="w2"><h3>ENSO since 1950</h3><div class="scrollx toend">{fig_roni}</div><figcaption><b>Fig. 5.</b> NOAA's Relative Oceanic Niño Index (RONI), three-month means, its official ENSO index since February 2026. Band: NOAA's ±0.5 °C. Strongest El Niño peaks: {esc(peak_list)} °C.</figcaption></figure>
<figure><h3>Southern Annular Mode, monthly</h3>{fig_sam}<figcaption><b>Fig. 6.</b> NOAA CPC AAO index, last 36 months. {esc(samr['note'])}. El Niño tends to favour negative SAM in spring–summer.</figcaption></figure>
<figure class="w2"><h3>Interdecadal Pacific Oscillation</h3><div class="scrollx toend">{fig_ipo}</div><figcaption><b>Fig. 7.</b> Tripole index from ERSSTv6 (grey: monthly; black: centred 13-year mean, which stops 6½ years before the present). {esc(by_driver['IPO'][0]['note'])}.</figcaption></figure>
<figure><h3>Seas around Australia</h3>{fig_sst}<figcaption><b>Fig. 8.</b> Sea surface temperature anomalies for {month_name(by_driver['Seas'][0]['as_of'])}, °C against 1991–2020, ERSSTv6 box means. Tropical mean: 20°S–20°N, all longitudes.</figcaption></figure>
</div>
</section>

<section id="australia">
<div class="sh"><h2>Rain and temperature</h2><p>The last 12 months over regions that approximate the Bureau's, from NOAA gauge analyses. Hover a cell for totals.</p></div>
<div class="two">
<figure><div class="scrollx">{rain_grid}</div><figcaption><b>Fig. 9.</b> Rainfall, percent above or below the 1991–2020 mean for each month (NOAA PREC/L 0.5°). Brown = drier, green = wetter, saturating at ±60%.</figcaption></figure>
<figure><div class="scrollx">{temp_grid}</div><figcaption><b>Fig. 10.</b> Mean air temperature, °C above or below the 1991–2020 mean for each month (NOAA GHCN-CAMS 0.5°). Saturates at ±2.5 °C.</figcaption></figure>
</div>
</section>

<section id="history">
<div class="sh"><h2>What history says</h2><p>Seasonal rainfall since 1950 (SAM since 1979), grouped by the state of two drivers. History, not a forecast: no two events play out the same.</p></div>
<div class="hist-note"><p>ENSO states use NOAA's relative index (RONI ±0.8 °C). The outlined cell is this year's combination; n is the number of years, and † marks cells resting on fewer than five, drawn paler.</p><p>Read the rows and columns together, not as separate effects. In spring ENSO and the IOD tend to occur together, and much of ENSO's effect on south-eastern Australia arrives through the Indian Ocean. Long-term drying in the south-west and south-east also sits inside these averages.</p></div>
<div class="two">
<figure><h3>South-eastern Australia, spring</h3><p class="ht-lead">{esc(hist_sentence('Southeastern Australia', 'SON', 'IOD', 'springs'))}</p>{hist_table('Southeastern Australia', 'SON', 'IOD', IOD_C)}<figcaption><b>Fig. 11.</b> September–November rainfall, percent of the 1991–2020 mean, by ENSO and IOD state. Hover a cell for its years.</figcaption></figure>
<figure><h3>Australia, summer</h3><p class="ht-lead">{esc(hist_sentence('Australia', 'DJF', 'SAM', 'summers'))}</p>{hist_table('Australia', 'DJF', 'SAM', SAM_C)}<figcaption><b>Fig. 12.</b> December–February rainfall, percent of the 1991–2020 mean, by ENSO and SAM state. Hover a cell for its years.</figcaption></figure>
</div>
</section>

<section id="methods">
<div class="sh"><h2>Outlooks and methods</h2><p>This page shows observed conditions only. For what comes next, use the agencies' forecasts.</p></div>
<div class="ref">
<div><h3>Official outlooks</h3><ul>
<li><a href="https://www.bom.gov.au/climate/enso/">Bureau of Meteorology: climate driver update</a> and <a href="https://www.bom.gov.au/climate/outlooks/">long-range forecast</a> (ACCESS-S)</li>
<li><a href="https://www.ecmwf.int/node/37665">ECMWF SEAS5 Niño plumes</a>; ECMWF also contributes to the Copernicus C3S multi-system seasonal forecast</li>
<li><a href="https://www.metoffice.gov.uk/research/climate/seasonal-to-decadal/gpc-outlooks">Met Office long-range outlooks (GloSea)</a></li>
<li><a href="https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/">NOAA CPC ENSO diagnostic discussion</a></li>
<li><a href="https://wmo.int/resources/publication-series/global-seasonal-climate-updates">WMO Global Seasonal Climate Update</a></li>
</ul></div>
<div><h3>Methods</h3><ul>
<li><b>ENSO.</b> Relative Niño 3.4 = S × (Niño 3.4 anomaly − 20°S–20°N tropical mean SST anomaly), with S per calendar month from ERSSTv6 (1950–2020), following <a href="https://doi.org/10.1175/JCLI-D-23-0406.1">L'Heureux et al. 2024</a> and <a href="https://doi.org/10.1088/1748-9326/abe9ed">van Oldenborgh et al. 2021</a>. The weekly index is computed here from NOAA OISST v2.1, so it differs slightly from BoM's (which uses its own SST analysis); the monthly RONI is NOAA CPC's. The traditional index is shown for comparison only.</li>
<li><b>IOD.</b> Dipole Mode Index: 50–70°E, 10°S–10°N minus 90–110°E, 10°S–0 (<a href="https://doi.org/10.1038/43854">Saji et al. 1999</a>), weekly from OISST v2.1 and monthly from ERSSTv6. Threshold ±0.4 °C (BoM); BoM declares an event only when values stay beyond it.</li>
<li><b>SAM.</b> NOAA CPC Antarctic Oscillation index, monthly. Positive SAM brings more rain to the southern part of the mainland east coast and less to western Tasmania in spring–summer, and less rain to the far south-west and parts of the south-east in winter (<a href="https://doi.org/10.1175/JCLI4134.1">Hendon et al. 2007</a>).</li>
<li><b>MJO.</b> NOAA's real-time OLR MJO index (ROMI), plotted with PC2 on x and −PC1 on y to match RMM phases (<a href="https://doi.org/10.1175/MWR-D-13-00301.1">Kiladis et al. 2014</a>). Impacts: <a href="https://doi.org/10.1175/2008JCLI2595.1">Wheeler et al. 2009</a>, <a href="https://doi.org/10.1175/JCLI-D-22-0357.1">Cowan et al. 2023</a>.</li>
<li><b>IPO.</b> Tripole index: SST anomaly 10°S–10°N, 170°E–90°W minus the mean of 25–45°N, 140°E–145°W and 50–15°S, 150°E–160°W, from ERSSTv6 (<a href="https://doi.org/10.1007/s00382-015-2525-1">Henley et al. 2015</a>); a centred 13-year mean stands in for their Chebyshev filter.</li>
<li><b>SPCZ and ITCZ.</b> Latitude of maximum GPCP v2.3 rainfall at each longitude, averaged over 155°E–140°W, 0–30°S (SPCZ; method reviewed by <a href="https://doi.org/10.1038/s43017-020-0078-2">Brown et al. 2020</a>) and over 110–150°E, 25°S–15°N (Australian-sector ITCZ / monsoon trough).</li>
<li><b>Rainfall and temperature.</b> NOAA PREC/L 0.5° (<a href="https://doi.org/10.1175/1525-7541%282002%29003%3C0249:GLPAYM%3E2.0.CO;2">Chen et al. 2002</a>) and GHCN-CAMS 0.5° land analyses, over regions approximating BoM's. Anomalies use 1991–2020. Thresholds: ENSO ±0.8 °C, IOD ±0.4 °C (BoM); SAM ±1 std monthly, ±0.5 seasonal (my choice).</li>
<li>All data files behind this page: <a href="data/">data/</a>. Every file carries the code that made it.</li>
</ul></div>
<div><h3>Known gaps</h3><ul>
<li>The subtropical ridge and atmospheric blocking (the blocking index at 140°E, <a href="https://doi.org/10.1175/MWR-D-13-00040.1">Pook et al. 2013</a>) are not shown. Their source, NOAA's NCEP/NCAR Reanalysis 1, ended on 17 March 2026 when NCEP replaced CDAS with CORe, and CORe is not yet on a server this pipeline can read.</li>
<li>SAM is a monthly mean. It changes within days, so this week's value can differ (check BoM's daily index).</li>
<li>The stratospheric polar vortex is not shown yet: no current data source is open to this pipeline since NCEP/NCAR Reanalysis 1 ended. Its surface effect is mainly a spring one: weak spring vortices push SAM negative and raise the odds of hot, dry extremes in eastern Australia (<a href="https://doi.org/10.1038/s41561-019-0456-x">Lim et al. 2019</a>). In winter the vortex mostly expands and contracts and usually has little surface effect, but the July–August 2024 warmings were followed by record negative daily SAM in early August (<a href="https://doi.org/10.1029/2025JD045089">Lim et al. 2025</a>). NASA's <a href="https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html">Ozone Watch</a> tracks the vortex with MERRA-2 and GEOS FP.</li>
<li>The PDO itself is not shown: NOAA's copy here stopped in 2025. The IPO tripole index covers the same Pacific-wide decadal pattern, and is the form most used for Australia (<a href="https://doi.org/10.1007/s003820050284">Power et al. 1999</a>).</li>
<li>The SPCZ and ITCZ positions are simple rainfall-maximum latitudes from 2.5° GPCP data, so month-to-month noise is large; the ITCZ index is defined here, not taken from the literature.</li>
<li>Rainfall and temperature are NOAA gauge analyses, not BoM's AGCD, and recent months rest on fewer stations. The Murray–Darling Basin and states are not separated.</li>
<li>The composites are simple averages with no significance test, and ENSO and the IOD are not independent in spring (<a href="https://doi.org/10.1175/2011JCLI4129.1">Cai et al. 2011</a>).</li>
</ul></div>
</div>
</section>
</main>
<footer><span>Sources: NOAA CPC (RONI, relative and traditional Niño 3.4, SOI, SAM) and NOAA PSL (ERSSTv6, OISST v2.1, ROMI, GPCP v2.3, PREC/L, GHCN-CAMS). Type: Public Sans (SIL OFL).</span><span>Built {built} · <a href="data/">Data files</a></span></footer>
</body>
</html>
"""

with open(os.path.join(OUT, "index.html"), "w") as f:
    f.write(page)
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
