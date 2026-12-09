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
nino = load("nino_weekly")
oni = load("oni")
dmi_w = load("dmi_weekly")
sam = load("sam_monthly")
mjo = load("mjo_daily")
rain = load("rain_recent")
comp = {r["key"]: r for r in load("rain_composites")}
classes = {r["driver"]: r["class"] for r in load("current_classes")}
seas = load("seas_monthly")

n34 = status["Niño 3.4 weekly SST anomaly"]
dmiw = status["DMI weekly"]
samr = status["SAM / AAO monthly"]
mjor = by_driver["MJO"][0]
oni_now = oni[-1]
oni_record = oni_now["oni"] >= max(r["oni"] for r in oni)

# ---------------------------------------------------------------------------
# Words that depend on the numbers
# ---------------------------------------------------------------------------
enso = classes["ENSO"]
if enso == "El Niño":
    strength = "record-strength" if oni_record else ("strong" if oni_now["oni"] >= 1.5 else "moderate" if oni_now["oni"] >= 1.0 else "weak")
    head = f"A {strength} El Niño"
elif enso == "La Niña":
    head = "La Niña" if oni_now["oni"] > -1.5 else "A strong La Niña"
else:
    head = "ENSO neutral"
iod = classes["IOD"]
same_way = (enso == "El Niño" and iod == "Positive IOD") or (enso == "La Niña" and iod == "Negative IOD")
if iod == "Neutral":
    head += ", with a neutral Indian Ocean."
elif same_way:
    head += ", with the Indian Ocean leaning the same way."
else:
    head += f", with a {iod.lower().replace('iod', 'IOD')}."

lede = (f"Niño 3.4 sea surface temperatures sit {fmt_signed(n34['value'], 1)} °C from normal "
        f"(week of {nice_date(n34['as_of'])}). The latest Oceanic Niño Index is {fmt_signed(oni_now['oni'])} °C"
        + (", the highest since records began in 1950." if oni_record else ".")
        + f" The Indian Ocean Dipole index is {fmt_signed(dmiw['value'])} °C and the Southern Annular Mode {fmt_signed(samr['value'])}.")

latest_dates = [n34["as_of"], dmiw["as_of"], mjor["as_of"]]
data_to = nice_date(max(latest_dates))

# ---------------------------------------------------------------------------
# Hero chart: last 52 weeks of Niño 3.4
# ---------------------------------------------------------------------------
wk = [r["nino34"] for r in nino[-52:]]
lo, hi, H = min(-1.5, min(wk) - 0.3), max(3, max(wk) + 0.5), 260
hero_svg = (f'<svg viewBox="0 0 1000 {H}" preserveAspectRatio="none" role="img" '
            f'aria-label="Weekly Niño 3.4 anomaly over the last 52 weeks" class="hero">'
            f'<rect x="0" y="{y_of(0.8, lo, hi, H):.1f}" width="1000" height="{y_of(-0.8, lo, hi, H) - y_of(0.8, lo, hi, H):.1f}" fill="#E7ECF0"/>'
            f'<line x1="0" x2="1000" y1="{y_of(0, lo, hi, H):.1f}" y2="{y_of(0, lo, hi, H):.1f}" class="zero"/>'
            f'<path d="{area_path(wk, 1000, H, lo, hi, lambda v: v)}" fill="{WARM if wk[-1] >= 0 else COOL}" fill-opacity=".12"/>'
            f'<path d="{line_path(wk, 1000, H, lo, hi)}" fill="none" stroke="{WARM if wk[-1] >= 0 else COOL}" stroke-width="2.5" '
            f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>')
hero_first = dt.date.fromisoformat(nino[-52]["date"]).strftime("%b %Y")
hero_last = dt.date.fromisoformat(nino[-1]["date"]).strftime("%b %Y")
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
cards = [
    card("ENSO · Niño 3.4", fmt_signed(n34["value"], 1), "°C", n34["state"].replace(" levels", ""), kind_of(n34["state"]),
         WARM if n34["value"] >= 0 else COOL, sparkline(wk, lo, hi, WARM if n34["value"] >= 0 else COOL),
         f"Weekly anomaly, {fmt_signed(n34['change'], 1)} °C over 4 weeks. SOI {fmt_signed(soi['value'], 1)} ({soi['state']})."),
    card("Indian Ocean Dipole", fmt_signed(dmiw["value"]), "°C", dmiw["state"].replace(" levels", ""), kind_of(dmiw["state"]),
         WARM if dmiw["value"] >= 0 else COOL, sparkline([r["dmi"] for r in dmi_w], -1.2, 1.2, WARM if dmiw["value"] >= 0 else COOL),
         f"Weekly DMI this year (thresholds ±0.4 °C). Latest month {fmt_signed(status['DMI monthly']['value'])} °C."),
    card("Southern Annular Mode", fmt_signed(samr["value"]), "std", classes["SAM"] + " (3-mo)", kind_of(classes["SAM"]), INK,
         sparkline([r["sam"] for r in sam[-36:]], -2.6, 2.6, INK),
         f"Monthly AAO index, last 3 years. Latest month {nice_date(samr['as_of'])[3:]}."),
    card("Madden–Julian Oscillation", f"{mjor['value']:.2f}", "amplitude", mjor["state"], "neutral", COOL,
         sparkline([r["amp"] for r in mjo], 0, max(2, max(r["amp"] for r in mjo)), COOL),
         f"Daily amplitude, last 120 days (1 = active). As of {nice_date(mjor['as_of'])}."),
]
for r in by_driver["Seas"]:
    if r["index"].startswith("Tasman"):
        cards.append(card("Tasman Sea SST", fmt_signed(r["value"]), "°C", r["state"].replace(" than normal", ""), kind_of(r["state"]), WARM if r["value"] >= 0 else COOL,
                          sparkline([x["tasman"] for x in seas[-36:]], -1.5, 2, WARM),
                          "Monthly anomaly, last 3 years. " + "; ".join(f"{x['index'].replace(' SST', '')} {fmt_signed(x['value'])}" for x in by_driver["Seas"] if not x["index"].startswith("Tasman")) + " °C."))
st = by_driver["STR"][0]
stale = st["note"] != ""
cards.append(card("Subtropical ridge", fmt_signed(st["value"]), "hPa", "Data paused" if stale else st["state"], "neutral", INK,
                  '<div style="height:56px"></div>',
                  f"Intensity anomaly, {nice_date(st['as_of'])[3:]}" + (", the last month in the source archive." if stale else ".")
                  + f" Blocking index {fmt_signed(by_driver['Blocking'][0]['value'], 1)} m/s."))

# ---------------------------------------------------------------------------
# ONI since 1980
# ---------------------------------------------------------------------------
oni80 = [r["oni"] for r in oni if r["year"] >= 1980]
olo, ohi = -2.4, max(3, max(oni80) + 0.2)
oni_svg = (f'<svg viewBox="0 0 1000 220" preserveAspectRatio="none" role="img" aria-label="Oceanic Niño Index since 1980" class="oni">'
           f'<path d="{area_path(oni80, 1000, 220, olo, ohi, lambda v: max(v, 0))}" fill="{WARM}"/>'
           f'<path d="{area_path(oni80, 1000, 220, olo, ohi, lambda v: min(v, 0))}" fill="{COOL}"/>'
           f'<line x1="0" x2="1000" y1="{y_of(0, olo, ohi, 220):.1f}" y2="{y_of(0, olo, ohi, 220):.1f}" class="zero"/></svg>')

# axis labels placed at their real dates (ONI rows are evenly spaced months)
oni80_rows = [r for r in oni if r["year"] >= 1980]
def oni_pos(season, year):
    i = next((k for k, r in enumerate(oni80_rows) if r["season"] == season and r["year"] == year), None)
    return None if i is None else 100 * i / (len(oni80_rows) - 1)
marks = [("1980", 0, "left"), ("1997–98", oni_pos("NDJ", 1997), "center"), ("2015–16", oni_pos("NDJ", 2015), "center"),
         (str(oni_now["year"]), 100, "right")]
oni_axis = "".join(
    f'<span style="position:absolute;{"left:0" if a == "left" else "right:0" if a == "right" else f"left:{p:.1f}%;transform:translateX(-50%)"}">{t}</span>'
    for t, p, a in marks if p is not None)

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
            rows.append(f'<div class="hcell{" now" if now else ""}" style="background:{bg};color:{fg}" title="{esc(r["years"] if r else "")}">'
                        f'<div class="serif hv">{fmt_signed(v, 0) + "%" if v is not None else "—"}</div>'
                        f'<div class="mono hn">n = {r["n"] if r else 0}</div></div>')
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
.hcell{padding:16px 8px;border-radius:10px;text-align:center}.hcell.now{outline:2px solid #16212B;outline-offset:-2px}
.hv{font-size:28px;line-height:1}.hn{font-size:11px;margin-top:4px;opacity:.85}
details{background:#FFFFFF;border:1px solid #DCE2E7;border-radius:14px;padding:20px}
details summary{cursor:pointer;font-weight:600}details ul{margin:12px 0 0;padding-left:1.2em;color:#3A4450}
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
<span class="eyebrow">Niño 3.4, week of {nice_date(n34['as_of'])}</span>
<span class="serif bignum" style="color:{hero_color}">{fmt_signed(n34['value'], 1)}°</span>
<span style="color:#3A4450">El Niño threshold +0.8 °C, La Niña −0.8 °C. {fmt_signed(n34['change'], 1)} °C in four weeks.</span>
</div>
<figure>{hero_svg}<figcaption><span class="mono">{hero_first}</span><span>Shaded band: neutral range, ±0.8 °C</span><span class="mono">{hero_last}</span></figcaption></figure>
</section>

<section style="display:flex;flex-direction:column;gap:20px">
<h2>The drivers this week</h2>
<div class="cards">{''.join(cards)}</div>
</section>

<section class="two">
<article class="panel"><h3>ENSO since 1980</h3>
<p class="note">Oceanic Niño Index (3-month running mean). Latest: {fmt_signed(oni_now['oni'])} °C ({oni_now['season']} {oni_now['year']}){", the highest on record" if oni_record else ""}.</p>
{oni_svg}<div class="mono" style="position:relative;height:18px;font-size:12px;color:#5B6470">{oni_axis}</div></article>
<article class="panel"><h3>MJO, last 40 days</h3>
<p class="note">Now in phase {mjo[-1]['phase']}, amplitude {mjo[-1]['amp']:.2f} (inside the circle = weak). The track ends at the dot.</p>
{mjo_svg}</article>
</section>

<section style="display:flex;flex-direction:column;gap:16px">
<div class="secthead"><h2>Rainfall, last 12 months</h2><span style="font-size:13px;color:#5B6470">% above or below the 1991–2020 mean for each month</span></div>
<div class="scroll">{''.join(heat)}</div>
</section>

<section style="display:flex;flex-direction:column;gap:20px">
<div style="display:flex;flex-direction:column;gap:8px;max-width:70ch"><h2>What history says</h2>
<p class="note">Seasonal rainfall since 1950 (SAM since 1979), grouped by the state of two drivers. The outlined cell is this year's combination; n is the number of years. History, not a forecast: no two events play out the same.</p></div>
<div class="histgrid">
<div class="panel"><h3>South-eastern Australia, spring</h3><p class="note">{esc(hist_sentence('Southeastern Australia', 'SON', 'IOD', 'springs'))}</p><div style="overflow-x:auto">{hist_table('Southeastern Australia', 'SON', 'IOD', IOD_C)}</div></div>
<div class="panel"><h3>Australia, summer</h3><p class="note">{esc(hist_sentence('Australia', 'DJF', 'SAM', 'summers'))}</p><div style="overflow-x:auto">{hist_table('Australia', 'DJF', 'SAM', SAM_C)}</div></div>
</div>
</section>

<details><summary>Methods, thresholds and caveats</summary><ul>
<li>Anomalies use a 1991–2020 base, except the ONI (NOAA's centred 30-year bases).</li>
<li>Thresholds: ENSO ±0.8 °C and IOD ±0.4 °C (Bureau of Meteorology); SAM ±1 std monthly and ±0.5 for seasonal and 3-month means.</li>
<li>The IOD is computed from NOAA OISST (weekly) and ERSSTv5 (monthly); the MJO uses NOAA's real-time OMI in RMM convention.</li>
<li>Rainfall is NOAA PREC/L 0.5° land analysis over regions approximating the Bureau's; recent months can be revised.</li>
<li>The subtropical ridge and blocking index come from NCEP/NCAR Reanalysis 1, whose NOAA archive stopped updating in March 2026.</li>
<li>All data files behind this page: <a href="data/">data/</a>.</li>
</ul></details>

<footer><span>Sources: NOAA CPC (Niño, ONI, SOI, SAM) and NOAA PSL (ERSSTv5, OISST, ROMI, PREC/L, NCEP/NCAR R1).</span><span>Built {built}</span></footer>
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
