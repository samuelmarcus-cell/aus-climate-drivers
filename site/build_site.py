"""
Build the static dashboard page from the pipeline's JSON outputs.

    python site/build_site.py dashboard_data _site

Reads the JSON files written by pipeline/drivers_pipeline.py from the first
folder and writes _site/index.html (plus a copy of the data under _site/data/).
Every chart is drawn here as inline SVG, so the page needs no JavaScript.
Standard library only.
"""
import sys, os, json, shutil, math, html, datetime as dt

DATA = sys.argv[1] if len(sys.argv) > 1 else "dashboard_data"
OUT = sys.argv[2] if len(sys.argv) > 2 else "_site"
os.makedirs(os.path.join(OUT, "data"), exist_ok=True)

WARM, COOL, INK, MUTED = "#B8432F", "#2C6E9E", "#16212B", "#5B6470"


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


# ---------------------------------------------------------------------------
# SVG helpers: map values to y pixels and build path strings
# ---------------------------------------------------------------------------
def y_of(v, lo, hi, H):
    return H - (v - lo) / (hi - lo) * H


def line_path(vals, W, H, lo, hi):
    pts = [(i * W / max(1, len(vals) - 1), y_of(v, lo, hi, H)) for i, v in enumerate(vals) if v is not None]
    return " ".join(("M" if k == 0 else "L") + f"{x:.1f} {y:.1f}" for k, (x, y) in enumerate(pts))


def area_path(vals, W, H, lo, hi, clip):
    z = y_of(0, lo, hi, H)
    pts = [f"L{i * W / max(1, len(vals) - 1):.2f} {y_of(clip(v), lo, hi, H):.1f}" for i, v in enumerate(vals)]
    return f"M0 {z:.1f} " + " ".join(pts) + f" L{W} {z:.1f} Z"


def sparkline(vals, lo, hi, color):
    if not vals:
        return '<div style="height:56px"></div>'
    z = y_of(0, lo, hi, 56)
    return (f'<svg viewBox="0 0 300 56" preserveAspectRatio="none" aria-hidden="true" class="spark">'
            f'<line x1="0" x2="300" y1="{z:.1f}" y2="{z:.1f}" class="zero"/>'
            f'<path d="{line_path(vals, 300, 56, lo, hi)}" fill="none" stroke="{color}" stroke-width="2" '
            f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>')


def shade(v, scale=60):
    """Brown (dry) to teal (wet) fill for a % rainfall anomaly, with a readable text colour."""
    if v is None:
        return "#EDF0F2", MUTED
    t = max(-1, min(1, v / scale))
    if t < 0:
        k = -t
        bg = f"rgb({round(242 - 67 * k)},{round(243 - 113 * k)},{round(244 - 174 * k)})"
    else:
        k = t
        bg = f"rgb({round(242 - 202 * k)},{round(243 - 113 * k)},{round(244 - 84 * k)})"
    return bg, "#FFFFFF" if k > 0.65 else INK


# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
status = {r["index"]: r for r in load("status")}
by_driver = {}
for r in load("status"):
    by_driver.setdefault(r["driver"], []).append(r)
relw = load("rnino34_weekly")          # weekly relative and traditional Niño 3.4 (OISST, computed)
roni = load("roni")                    # NOAA's official ENSO index since Feb 2026
peaks = load("enso_peaks")
dmi_w = load("dmi_weekly")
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
trop = status["Tropical mean SST (20°S–20°N)"]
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
        + dt.date.fromisoformat(samr['as_of'][:10]).strftime('%B') + ".")

latest_dates = [n34["as_of"], dmiw["as_of"], mjor["as_of"]]
data_to = nice_date(max(latest_dates))

# ---------------------------------------------------------------------------
# Hero chart: weekly relative Niño 3.4 this year, with the traditional index for comparison
# ---------------------------------------------------------------------------
wk = [r["rnino34"] for r in relw]
wk_t = [r["nino34"] for r in relw]
lo, hi, H = min(-1.5, min(wk + wk_t) - 0.3), max(3, max(wk + wk_t) + 0.4), 260
hero_svg = (f'<svg viewBox="0 0 1000 {H}" preserveAspectRatio="none" role="img" '
            f'aria-label="Weekly relative Niño 3.4 index this year, with the traditional index for comparison" class="hero">'
            f'<rect x="0" y="{y_of(0.8, lo, hi, H):.1f}" width="1000" height="{y_of(-0.8, lo, hi, H) - y_of(0.8, lo, hi, H):.1f}" fill="#E7ECF0"/>'
            f'<line x1="0" x2="1000" y1="{y_of(0, lo, hi, H):.1f}" y2="{y_of(0, lo, hi, H):.1f}" class="zero"/>'
            f'<path d="{line_path(wk_t, 1000, H, lo, hi)}" fill="none" stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="5 4" '
            f'vector-effect="non-scaling-stroke"/>'
            f'<path d="{area_path(wk, 1000, H, lo, hi, lambda v: v)}" fill="{WARM if wk[-1] >= 0 else COOL}" fill-opacity=".12"/>'
            f'<path d="{line_path(wk, 1000, H, lo, hi)}" fill="none" stroke="{WARM if wk[-1] >= 0 else COOL}" stroke-width="2.5" '
            f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>')
hero_first = dt.date.fromisoformat(relw[0]["date"]).strftime("%-d %b %Y")
hero_last = dt.date.fromisoformat(relw[-1]["date"]).strftime("%-d %b %Y")
hero_color = WARM if n34["value"] >= 0 else COOL

# ---------------------------------------------------------------------------
# Driver cards
# ---------------------------------------------------------------------------
def tag_style(kind):
    return {"warm": ("#F4DCD5", "#8A2E1F"), "cool": ("#D8E6F1", "#1F4F73")}.get(kind, ("#E8ECEF", "#4A515B"))


def card(label, value, unit, tag, kind, color, spark, note):
    bg, fg = tag_style(kind)
    return (f'<article class="card"><div class="card-top"><span class="eyebrow">{esc(label)}</span>'
            f'<span class="tag" style="background:{bg};color:{fg}">{esc(tag)}</span></div>'
            f'<div class="card-val"><span class="serif big" style="color:{color}">{esc(value)}</span>'
            f'<span class="mono unit">{esc(unit)}</span></div>{spark}<p class="note">{esc(note)}</p></article>')


def kind_of(state):
    if any(w in state for w in ("El Niño", "Positive", "Warmer")):
        return "warm"
    if any(w in state for w in ("La Niña", "Negative", "Cooler")):
        return "cool"
    return "neutral"


soi = status["SOI (standardised)"]
roni_row = by_driver["ENSO"][1]
cards = [
    card("ENSO · relative Niño 3.4", fmt_signed(n34["value"], 2), "°C", n34["state"].replace(" levels", ""), kind_of(n34["state"]),
         WARM if n34["value"] >= 0 else COOL, sparkline(wk, lo, hi, WARM if n34["value"] >= 0 else COOL),
         f"Weekly, {fmt_signed(n34['change'], 2)} °C over 4 weeks. RONI {fmt_signed(rv)} °C; "
         f"traditional index {fmt_signed(trad['value'], 1)} °C. SOI {fmt_signed(soi['value'], 1)}."),
    card("Indian Ocean Dipole", fmt_signed(dmiw["value"]), "°C", dmiw["state"], kind_of(dmiw["state"].replace("Above positive", "Positive").replace("Below negative", "Negative")),
         WARM if dmiw["value"] >= 0 else COOL, sparkline([r["dmi"] for r in dmi_w], -1.2, 1.2, WARM if dmiw["value"] >= 0 else COOL),
         dmiw["note"] + f". Latest month {fmt_signed(status['DMI monthly']['value'])} °C."),
    card("Southern Annular Mode", fmt_signed(samr["value"]), "std", "Monthly mean", "neutral", INK,
         sparkline([r["sam"] for r in sam[-36:]], -2.6, 2.6, INK),
         f"{dt.date.fromisoformat(samr['as_of'][:10]).strftime('%B')} average, last 3 years shown. SAM swings over 1–3 weeks, "
         "so check BoM's daily index for this week."),
    card("Madden–Julian Oscillation", f"{mjor['value']:.2f}", "amplitude", mjor["state"], "neutral", COOL,
         sparkline([r["amp"] for r in mjo], 0, max(2, max(r["amp"] for r in mjo)), COOL),
         f"Daily amplitude, last 120 days (1 = active). As of {nice_date(mjor['as_of'])}."),
]
for r in by_driver["Seas"]:
    if r["index"].startswith("Tasman"):
        others = [x for x in by_driver["Seas"] if not x["index"].startswith("Tasman") and not x["index"].startswith("Tropical")]
        cards.append(card("Tasman Sea SST", fmt_signed(r["value"]), "°C", r["state"].replace(" than normal", ""), kind_of(r["state"]), WARM if r["value"] >= 0 else COOL,
                          sparkline([x["tasman"] for x in seas[-36:]], -1.5, 2, WARM),
                          "Monthly anomaly, last 3 years. " + "; ".join(f"{x['index'].replace(' SST', '')} {fmt_signed(x['value'])}" for x in others)
                          + f" °C. Whole tropics {fmt_signed(trop['value'])} °C."))
ipo_row, spcz_row, itcz_row = by_driver["IPO"][0], by_driver["SPCZ"][0], by_driver["ITCZ"][0]
cz = [r for r in conv if r["spcz_anom"] is not None]
cards.append(card("Interdecadal Pacific Osc.", fmt_signed(ipo_row["value"]), "°C", ipo_row["state"].replace(" phase", ""),
                  kind_of(ipo_row["state"].replace("Positive (warm)", "Warmer").replace("Negative (cool)", "Cooler")), INK,
                  sparkline([r["tpi_13yr"] for r in ipo if r["tpi_13yr"] is not None][-480:], -0.8, 0.8, INK),
                  "Tripole index, last 12 months. Line: 13-year mean over 40 years. " + ipo_row["note"] + "."))
cards.append(card("SPCZ position", fmt_signed(spcz_row["value"], 1), "° lat", spcz_row["state"], "neutral", COOL,
                  sparkline([r["spcz_anom"] for r in cz[-36:]], -8, 8, COOL),
                  f"{dt.date.fromisoformat(spcz_row['as_of'][:10]).strftime('%b %Y')} anomaly (+ = north). " + spcz_row["note"] + "."))
cards.append(card("ITCZ / monsoon trough", fmt_signed(itcz_row["value"], 1), "° lat", itcz_row["state"], "neutral", COOL,
                  sparkline([r["itcz_anom"] for r in cz[-36:]], -8, 8, COOL),
                  f"{dt.date.fromisoformat(itcz_row['as_of'][:10]).strftime('%b %Y')} anomaly over 110–150°E (+ = north). " + itcz_row["note"] + "."))
# ---------------------------------------------------------------------------
# RONI since 1980 (official index), axis labels at their real dates
# ---------------------------------------------------------------------------
r80_rows = [r for r in roni if r["year"] >= 1980]
r80 = [r["roni"] for r in r80_rows]
olo, ohi = -2.4, max(2.8, max(r80) + 0.2)
oni_svg = (f'<svg viewBox="0 0 1000 220" preserveAspectRatio="none" role="img" aria-label="Relative Oceanic Niño Index since 1980" class="oni">'
           f'<path d="{area_path(r80, 1000, 220, olo, ohi, lambda v: max(v, 0))}" fill="{WARM}"/>'
           f'<path d="{area_path(r80, 1000, 220, olo, ohi, lambda v: min(v, 0))}" fill="{COOL}"/>'
           f'<line x1="0" x2="1000" y1="{y_of(0, olo, ohi, 220):.1f}" y2="{y_of(0, olo, ohi, 220):.1f}" class="zero"/></svg>')


def r_pos(season, year):
    i = next((k for k, r in enumerate(r80_rows) if r["season"] == season and r["year"] == year), None)
    return None if i is None else 100 * i / (len(r80_rows) - 1)


marks = [("1982–83", r_pos("NDJ", 1982), "center"), ("1997–98", r_pos("NDJ", 1997), "center"),
         ("2015–16", r_pos("NDJ", 2015), "center"), (str(roni_now["year"]), 100, "right")]
oni_axis = "".join(
    f'<span style="position:absolute;{"left:0" if a == "left" else "right:0" if a == "right" else f"left:{p:.1f}%;transform:translateX(-50%)"}">{t}</span>'
    for t, p, a in marks if p is not None)
peak_list = "; ".join(f"{p['event']} {fmt_signed(p['peak_roni'])}" + (" (so far)" if p["current"] else "") for p in peaks[:5])

# ---------------------------------------------------------------------------
# MJO phase diagram (RMM convention; SVG y points down, so flip RMM2)
# ---------------------------------------------------------------------------
track = [(r["rmm1"], -r["rmm2"]) for r in mjo[-40:]]
R = max(3, math.ceil(max(max(abs(a), abs(b)) for a, b in track) + 0.3))
labels = [(1, -0.87, 0.4), (2, -0.4, 0.92), (3, 0.33, 0.92), (4, 0.83, 0.4), (5, 0.83, -0.3), (6, 0.33, -0.83), (7, -0.4, -0.83), (8, -0.87, -0.3)]
mjo_svg = (f'<svg viewBox="{-R - .3} {-R - .3} {2 * R + .6} {2 * R + .6}" role="img" class="mjo" '
           f'aria-label="MJO phase diagram of the last 40 days, now in phase {mjo[-1]["phase"]}">'
           f'<rect x="{-R}" y="{-R}" width="{2 * R}" height="{2 * R}" fill="none" stroke="#D3DAE0" stroke-width=".02"/>'
           + "".join(f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="#D3DAE0" stroke-width=".02"/>'
                     for a, b, c, d in [(-R, 0, R, 0), (0, -R, 0, R), (-R, -R, R, R), (-R, R, R, -R)])
           + '<circle cx="0" cy="0" r="1" fill="#F7F9FA" stroke="#9AA5AF" stroke-width=".025"/>'
           + f'<path d="{" ".join(("M" if i == 0 else "L") + f"{a:.3f} {b:.3f}" for i, (a, b) in enumerate(track))}" fill="none" stroke="{COOL}" stroke-width=".05" stroke-linejoin="round"/>'
           + f'<circle cx="{track[-1][0]:.3f}" cy="{track[-1][1]:.3f}" r=".14" fill="{WARM}"/>'
           + "".join(f'<text x="{x * R:.2f}" y="{y * R:.2f}" font-size="{R * .11:.2f}" fill="{MUTED}" text-anchor="middle">{p}</text>' for p, x, y in labels)
           + "</svg>")

# ---------------------------------------------------------------------------
# Rainfall heatmap: last 12 months x regions
# ---------------------------------------------------------------------------
months = sorted({r["date"] for r in rain})[-12:]
regions = list(dict.fromkeys(r["region"] for r in rain))
cell = {(r["region"], r["date"]): r for r in rain}
heat = ['<div class="heat" style="grid-template-columns:200px repeat(12,minmax(44px,1fr))"><span></span>']
heat += [f'<span class="mono mth">{dt.date.fromisoformat(m).strftime("%b %y")}</span>' for m in months]
for reg in regions:
    heat.append(f'<span class="reg">{esc(reg)}</span>')
    for m in months:
        r = cell.get((reg, m))
        v = r["anom_pct"] if r else None
        bg, fg = shade(v)
        tip = f'{reg}, {dt.date.fromisoformat(m).strftime("%B %Y")}: {r["rain_mm"]:.0f} mm' if r else ""
        heat.append(f'<span class="mono hc" title="{esc(tip)}" style="background:{bg};color:{fg}">{fmt_signed(v, 0) if v is not None else "–"}</span>')
heat.append("</div>")


def tshade(v):
    """Blue (cool) to red (warm) fill for a temperature anomaly in deg C, saturating at 2.5."""
    if v is None:
        return "#EDF0F2", MUTED
    t = max(-1, min(1, v / 2.5))
    k = abs(t)
    bg = (f"rgb({round(242 - 58 * k)},{round(243 - 176 * k)},{round(244 - 197 * k)})" if t > 0 else
          f"rgb({round(242 - 198 * k)},{round(243 - 133 * k)},{round(244 - 86 * k)})")
    return bg, "#FFFFFF" if k > 0.6 else INK


tmonths = sorted({r["date"] for r in temp})[-12:]
tcell = {(r["region"], r["date"]): r for r in temp}
theat = ['<div class="heat" style="grid-template-columns:200px repeat(12,minmax(44px,1fr))"><span></span>']
theat += [f'<span class="mono mth">{dt.date.fromisoformat(m).strftime("%b %y")}</span>' for m in tmonths]
for reg in regions:
    theat.append(f'<span class="reg">{esc(reg)}</span>')
    for m in tmonths:
        r = tcell.get((reg, m))
        v = r["anom_c"] if r else None
        bg, fg = tshade(v)
        theat.append(f'<span class="mono hc" style="background:{bg};color:{fg}">{fmt_signed(v, 1) if v is not None else "–"}</span>')
theat.append("</div>")

# ---------------------------------------------------------------------------
# History tables
# ---------------------------------------------------------------------------
def hist_table(region, season, other, other_classes):
    rows = ['<div class="hist" style="grid-template-columns:110px repeat(3,minmax(96px,1fr))"><span></span>']
    rows += [f'<span class="hh">{esc(c)}</span>' for c in other_classes]
    for e in ["El Niño", "Neutral", "La Niña"]:
        rows.append(f'<span class="reg">{e}</span>')
        for o in other_classes:
            r = comp.get(f"{region}|{season}|{other}|{e}|{o}")
            v = r["anom_pct"] if r and r["n"] else None
            bg, fg = shade(v)
            now = e == classes["ENSO"] and o == classes[other]
            small = bool(r) and 0 < r["n"] < 5
            rows.append(f'<div class="hcell{" now" if now else ""}{" small" if small else ""}" style="background:{bg};color:{fg}" title="{esc(r["years"] if r else "")}">'
                        f'<div class="serif hv">{fmt_signed(v, 0) + "%" if v is not None else "—"}</div>'
                        f'<div class="mono hn">n = {r["n"] if r else 0}{" · small sample" if small else ""}</div></div>')
    rows.append("</div>")
    return "".join(rows)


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
*{box-sizing:border-box}
body{margin:0;background:#F7F9FA;color:#16212B;font-family:'IBM Plex Sans',system-ui,sans-serif;font-size:15px;line-height:1.55}
a{color:#2C6E9E}a:hover{color:#16212B}
.wrap{max-width:1200px;margin:0 auto;padding:56px 32px 72px;display:flex;flex-direction:column;gap:56px}
.mono{font-family:'IBM Plex Mono',ui-monospace,monospace;font-variant-numeric:tabular-nums}
.serif{font-family:'Archivo',system-ui,sans-serif;font-weight:600;letter-spacing:-.01em}
.eyebrow{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:#5B6470}
header{display:flex;flex-direction:column;gap:20px;border-bottom:1px solid #D3DAE0;padding-bottom:40px}
.mast{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}
h1{margin:0;font-family:'Archivo',system-ui,sans-serif;font-weight:600;font-size:clamp(40px,6vw,76px);line-height:1.02;letter-spacing:-.02em;max-width:19ch}
h2{margin:0;font-family:'Archivo',system-ui,sans-serif;font-weight:600;font-size:32px}
h3{margin:0;font-family:'Archivo',system-ui,sans-serif;font-weight:600;font-size:26px}
.lede{margin:0;max-width:62ch;font-size:18px;color:#3A4450}
.herorow{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:40px;align-items:end}
.herorow figure{margin:0;grid-column:span 2;min-width:0}
.bignum{font-size:120px;line-height:.9;letter-spacing:-.03em}
svg.hero{width:100%;height:240px;display:block;overflow:visible}
svg .zero{stroke:#9AA5AF;stroke-width:1;vector-effect:non-scaling-stroke}
figcaption,.axis{display:flex;justify-content:space-between;font-size:12px;color:#5B6470;margin-top:8px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:20px}
.card{background:#FFFFFF;border:1px solid #DCE2E7;border-radius:14px;padding:22px;display:flex;flex-direction:column;gap:10px;min-width:0}
.card-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.tag{font-size:12px;font-weight:600;padding:3px 9px;border-radius:999px;white-space:nowrap}
.card-val{display:flex;align-items:baseline;gap:8px}.big{font-size:44px;line-height:1}.unit{font-size:13px;color:#5B6470}
svg.spark{width:100%;height:56px;display:block}svg.spark .zero{stroke:#D3DAE0}
.note{margin:0;font-size:14px;color:#3A4450}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr));gap:20px}
.panel{background:#FFFFFF;border:1px solid #DCE2E7;border-radius:14px;padding:24px;display:flex;flex-direction:column;gap:12px;min-width:0}
svg.oni{width:100%;height:220px;display:block}
svg.mjo{width:100%;max-width:300px;aspect-ratio:1;display:block;margin:0 auto}svg.mjo text{font-family:"IBM Plex Sans",sans-serif}
.secthead{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:12px}
.scroll{overflow-x:auto;background:#FFFFFF;border:1px solid #DCE2E7;border-radius:14px;padding:20px}
.heat{display:grid;gap:4px;min-width:760px}.mth{font-size:11px;color:#5B6470;text-align:center}
.reg{font-size:14px;align-self:center}.hc{font-size:12px;text-align:center;padding:10px 0;border-radius:6px}
.histgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:32px}
.hist{display:grid;gap:6px;min-width:420px}.hh{font-size:12px;color:#5B6470;text-align:center;align-self:end}
.hcell{padding:16px 8px;border-radius:10px;text-align:center}.hcell.small{opacity:.55}.hcell.now{outline:2px solid #16212B;outline-offset:-2px}
.hv{font-size:28px;line-height:1}.hn{font-size:11px;margin-top:4px;opacity:.85}
details{background:#FFFFFF;border:1px solid #DCE2E7;border-radius:14px;padding:20px}
details summary{cursor:pointer;font-weight:600}details ul{margin:8px 0 0;padding-left:1.2em;color:#3A4450}details ul li{margin-bottom:6px}details h4{margin:16px 0 0;font-size:14px}
.links{margin:0;padding-left:1.2em;color:#3A4450}.links li{margin-bottom:4px}
footer{border-top:1px solid #D3DAE0;padding-top:24px;display:flex;flex-wrap:wrap;justify-content:space-between;gap:16px;font-size:13px;color:#5B6470}
@media (max-width:640px){.wrap{padding:32px 18px 48px;gap:40px}.bignum{font-size:88px}.herorow figure{grid-column:auto}}
"""

built = dt.datetime.now(dt.timezone.utc).strftime("%-d %b %Y, %H:%M UTC")
page = f"""<!doctype html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Australian Climate Drivers · Weekly brief</title>
<meta name="description" content="{esc(head)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header>
<div class="mast eyebrow"><span>Australian Climate Drivers · Weekly brief</span><span class="mono" style="letter-spacing:.04em">Data to {data_to} · Refreshed weekly</span></div>
<h1>{esc(head)}</h1>
<p class="lede">{esc(lede)}</p>
</header>

<section class="herorow">
<div style="display:flex;flex-direction:column;gap:6px">
<span class="eyebrow">Relative Niño 3.4, week ending {nice_date(n34['as_of'])}</span>
<span class="serif bignum" style="color:{hero_color}">{fmt_signed(n34['value'], 1)}°</span>
<span style="color:#3A4450">El Niño threshold +0.8 °C, La Niña −0.8 °C (Bureau of Meteorology). {fmt_signed(n34['change'], 2)} °C in four weeks.</span>
</div>
<figure>{hero_svg}<figcaption><span class="mono">{hero_first}</span><span>Solid: relative index. Dashed: traditional index, inflated by background ocean warming. Band: ±0.8 °C</span><span class="mono">{hero_last}</span></figcaption></figure>
</section>

<section style="display:flex;flex-direction:column;gap:20px">
<h2>The drivers this week</h2>
<div class="cards">{''.join(cards)}</div>
</section>

<section class="two">
<article class="panel"><h3>ENSO since 1980</h3>
<p class="note">NOAA's Relative Oceanic Niño Index (RONI), its official ENSO index since February 2026. Strongest El Niño peaks since 1950: {esc(peak_list)} °C.</p>
{oni_svg}<div class="mono" style="position:relative;height:18px;font-size:12px;color:#5B6470">{oni_axis}</div></article>
<article class="panel"><h3>MJO, last 40 days</h3>
<p class="note">Now in phase {mjo[-1]['phase']}, amplitude {mjo[-1]['amp']:.2f} (inside the circle = weak). The track ends at the dot. In summer, active phases 5–6 raise the chance of above-median weekly rain across northern Australia, and phases 8, 1 and 2 lower it.</p>
{mjo_svg}</article>
</section>

<section style="display:flex;flex-direction:column;gap:16px">
<div class="secthead"><h2>Rainfall, last 12 months</h2><span style="font-size:13px;color:#5B6470">% above or below the 1991–2020 mean for each month</span></div>
<div class="scroll">{''.join(heat)}</div>
</section>

<section style="display:flex;flex-direction:column;gap:16px">
<div class="secthead"><h2>Temperature, last 12 months</h2><span style="font-size:13px;color:#5B6470">Mean air temperature, °C above or below the 1991–2020 mean for each month</span></div>
<div class="scroll">{''.join(theat)}</div>
</section>

<section style="display:flex;flex-direction:column;gap:20px">
<div style="display:flex;flex-direction:column;gap:8px;max-width:72ch"><h2>What history says</h2>
<p class="note">Seasonal rainfall since 1950 (SAM since 1979), grouped by the state of two drivers. ENSO states use NOAA's relative index (RONI ±0.8 °C). The outlined cell is this year's combination; n is the number of years, and faded cells rest on fewer than five. History, not a forecast: no two events play out the same.</p>
<p class="note">Read the rows and columns together, not as separate effects. In spring ENSO and the IOD tend to occur together, and much of ENSO's effect on south-eastern Australia arrives through the Indian Ocean. Long-term drying in the south-west and south-east also sits inside these averages.</p></div>
<div class="histgrid">
<div class="panel"><h3>South-eastern Australia, spring</h3><p class="note">{esc(hist_sentence('Southeastern Australia', 'SON', 'IOD', 'springs'))}</p><div style="overflow-x:auto">{hist_table('Southeastern Australia', 'SON', 'IOD', IOD_C)}</div></div>
<div class="panel"><h3>Australia, summer</h3><p class="note">{esc(hist_sentence('Australia', 'DJF', 'SAM', 'summers'))}</p><div style="overflow-x:auto">{hist_table('Australia', 'DJF', 'SAM', SAM_C)}</div></div>
</div>
</section>

<section class="panel" style="gap:10px">
<h3>Official outlooks</h3>
<p class="note">This page shows observed conditions only. For what comes next, use the agencies' forecasts:</p>
<ul class="links">
<li><a href="https://www.bom.gov.au/climate/enso/">Bureau of Meteorology: climate driver update</a> and <a href="https://www.bom.gov.au/climate/outlooks/">long-range forecast</a> (ACCESS-S)</li>
<li><a href="https://www.ecmwf.int/node/37665">ECMWF SEAS5 Niño plumes</a> (ECMWF also contributes to the Copernicus C3S multi-system seasonal forecast)</li>
<li><a href="https://www.metoffice.gov.uk/research/climate/seasonal-to-decadal/gpc-outlooks">Met Office long-range outlooks (GloSea)</a></li>
<li><a href="https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/">NOAA CPC ENSO diagnostic discussion</a> and <a href="https://wmo.int/resources/publication-series/global-seasonal-climate-updates">WMO Global Seasonal Climate Update</a></li>
</ul>
</section>

<details><summary>Methods, sources and known gaps</summary>
<h4>Methods</h4><ul>
<li><b>ENSO.</b> Relative Niño 3.4 = S × (Niño 3.4 anomaly − 20°S–20°N tropical mean SST anomaly), with S per calendar month from ERSSTv6 (1950–2020), following <a href="https://doi.org/10.1175/JCLI-D-23-0406.1">L'Heureux et al. 2024</a> and <a href="https://doi.org/10.1088/1748-9326/abe9ed">van Oldenborgh et al. 2021</a>. The weekly index is computed here from NOAA OISST v2.1, so it differs slightly from BoM's (which uses its own SST analysis); the monthly RONI is NOAA CPC's. The traditional index is shown for comparison only.</li>
<li><b>IOD.</b> Dipole Mode Index: 50–70°E, 10°S–10°N minus 90–110°E, 10°S–0 (<a href="https://doi.org/10.1038/43854">Saji et al. 1999</a>), weekly from OISST v2.1 and monthly from ERSSTv6. Threshold ±0.4 °C (BoM); BoM declares an event only when values stay beyond it.</li>
<li><b>SAM.</b> NOAA CPC Antarctic Oscillation index, monthly. Positive SAM brings more rain to the southern part of the mainland east coast and less to western Tasmania in spring–summer, and less rain to the far south-west and parts of the south-east in winter (<a href="https://doi.org/10.1175/JCLI4134.1">Hendon et al. 2007</a>).</li>
<li><b>MJO.</b> NOAA's real-time OLR MJO index (ROMI), plotted with PC2 on x and −PC1 on y to match RMM phases (<a href="https://doi.org/10.1175/MWR-D-13-00301.1">Kiladis et al. 2014</a>). Impacts: <a href="https://doi.org/10.1175/2008JCLI2595.1">Wheeler et al. 2009</a>, <a href="https://doi.org/10.1175/JCLI-D-22-0357.1">Cowan et al. 2023</a>.</li>
<li><b>IPO.</b> Tripole index: SST anomaly 10°S–10°N, 170°E–90°W minus the mean of 25–45°N, 140°E–145°W and 50–15°S, 150°E–160°W, from ERSSTv6 (<a href="https://doi.org/10.1007/s00382-015-2525-1">Henley et al. 2015</a>); a centred 13-year mean stands in for their Chebyshev filter.</li>
<li><b>SPCZ and ITCZ.</b> Latitude of maximum GPCP v2.3 rainfall at each longitude, averaged over 155°E–140°W, 0–30°S (SPCZ; method reviewed by <a href="https://doi.org/10.1038/s43017-020-0078-2">Brown et al. 2020</a>) and over 110–150°E, 25°S–15°N (Australian-sector ITCZ / monsoon trough).</li>
<li><b>Rainfall and temperature.</b> NOAA PREC/L 0.5° (<a href="https://doi.org/10.1175/1525-7541%282002%29003%3C0249:GLPAYM%3E2.0.CO;2">Chen et al. 2002</a>) and GHCN-CAMS 0.5° land analyses, over regions approximating BoM's. Anomalies use 1991–2020. Thresholds: ENSO ±0.8 °C, IOD ±0.4 °C (BoM); SAM ±1 std monthly, ±0.5 seasonal (my choice).</li>
<li>All data files behind this page: <a href="data/">data/</a>. Every file carries the code that made it.</li>
</ul>
<h4>Known gaps</h4><ul>
<li>The subtropical ridge and atmospheric blocking (the blocking index at 140°E, <a href="https://doi.org/10.1175/MWR-D-13-00040.1">Pook et al. 2013</a>) are not shown. Their source, NOAA's NCEP/NCAR Reanalysis 1, ended on 17 March 2026 when NCEP replaced CDAS with CORe, and CORe is not yet on a server this pipeline can read.</li>
<li>SAM is a monthly mean. It changes within days, so this week's value can differ (check BoM's daily index). El Niño tends to favour negative SAM in spring–summer.</li>
<li>The stratospheric polar vortex is not shown yet: no current data source is open to this pipeline since NCEP/NCAR Reanalysis 1 ended. Its surface effect is mainly a spring one: weak spring vortices push SAM negative and raise the odds of hot, dry extremes in eastern Australia (<a href="https://doi.org/10.1038/s41561-019-0456-x">Lim et al. 2019</a>). In winter the vortex mostly expands and contracts and usually has little surface effect, but the July–August 2024 warmings were followed by record negative daily SAM in early August (<a href="https://doi.org/10.1029/2025JD045089">Lim et al. 2025</a>). NASA's <a href="https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html">Ozone Watch</a> tracks the vortex with MERRA-2 and GEOS FP.</li>
<li>The PDO itself is not shown: NOAA's copy here stopped in 2025. The IPO tripole index covers the same Pacific-wide decadal pattern, and is the form most used for Australia (<a href="https://doi.org/10.1007/s003820050284">Power et al. 1999</a>).</li>
<li>The SPCZ and ITCZ positions are simple rainfall-maximum latitudes from 2.5° GPCP data, so month-to-month noise is large; the ITCZ index is defined here, not taken from the literature.</li>
<li>Rainfall and temperature are NOAA gauge analyses, not BoM's AGCD, and recent months rest on fewer stations. The Murray–Darling Basin and states are not separated.</li>
<li>The composites are simple averages with no significance test, and ENSO and the IOD are not independent in spring (<a href="https://doi.org/10.1175/2011JCLI4129.1">Cai et al. 2011</a>).</li>
</ul></details>

<footer><span>Sources: NOAA CPC (RONI, relative and traditional Niño 3.4, SOI, SAM) and NOAA PSL (ERSSTv6, OISST v2.1, ROMI, GPCP v2.3, PREC/L, GHCN-CAMS).</span><span>Built {built}</span></footer>
</div>
</body>
</html>
"""

with open(os.path.join(OUT, "index.html"), "w") as f:
    f.write(page)
for fn in os.listdir(DATA):
    if fn.endswith(".json"):
        shutil.copy(os.path.join(DATA, fn), os.path.join(OUT, "data", fn))
with open(os.path.join(OUT, "data", "index.html"), "w") as f:
    f.write("<!doctype html><meta charset='utf-8'><title>Data files</title><ul>"
            + "".join(f'<li><a href="{fn}">{fn}</a></li>' for fn in sorted(os.listdir(DATA)) if fn.endswith(".json")) + "</ul>")
print("wrote", os.path.join(OUT, "index.html"))
