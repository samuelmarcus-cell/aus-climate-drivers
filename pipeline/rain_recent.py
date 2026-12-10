"""
Recent Australian rainfall from SILO, which the Queensland Government builds from Bureau of Meteorology
station observations (CC BY 4.0). The Bureau's own gridded analysis (AGCD) has no public copy newer
than about a year, so SILO's monthly grids carry the page's recent rainfall.

    python pipeline/rain_recent.py dashboard_data cache

Writes dashboard_data/rain_recent.json and dashboard_data/maps/rain3_pct.png.

How it works
------------
1. SILO publishes one NetCDF file per year of monthly rainfall totals (0.05 degree grid) in an open
   Amazon S3 bucket. Each file is read and averaged into 0.25 degree cells (5 x 5 blocks), which is
   plenty for a national map and keeps the cache small.
2. The first run reads every year from 1900, once, and caches two things:
   - cache/silo_regions.csv: monthly area-mean rainfall for six regions (the same approximations of the
     Bureau's regions that the history tables use), 1900 onward;
   - cache/silo_clim_0p25.npz: the 1991-2020 mean for each calendar month on the 0.25 degree grid.
   Later runs read only the previous and the current year.
3. For the last complete month, the last three months and the last twelve months, each region gets its
   total, the total as a percentage of the 1991-2020 average for the same months, and its decile among
   the same months in every year since 1900 (decile 1 = driest tenth of years, 10 = wettest tenth).
4. The map shows the last three months' rainfall as a percentage of the 1991-2020 average.
"""
import sys, os, json, math, datetime as dt, tempfile, urllib.request
import numpy as np
import pandas as pd

OUT = sys.argv[1] if len(sys.argv) > 1 else "dashboard_data"
CACHE = sys.argv[2] if len(sys.argv) > 2 else "cache"
os.makedirs(os.path.join(OUT, "maps"), exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__))

SILO = "https://s3-ap-southeast-2.amazonaws.com/silo-open-data/Official/annual/monthly_rain/{y}.monthly_rain.nc"
SILO_PAGE = "https://www.longpaddock.qld.gov.au/silo/gridded-data/"
FIRST, CLIM = int(os.environ.get("SILO_FIRST", 1900)), (1991, 2020)   # SILO_FIRST: a later start, for quick tests only
TODAY = dt.date.today()


def region_masks(lat, lon):
    """Same approximations of the Bureau's regions as pipeline/drivers_pipeline.py."""
    LA, LO = np.meshgrid(lat, lon, indexing="ij")
    return {
        "Australia": np.ones_like(LA, bool),
        "Northern Australia": LA > -26,
        "Southern Australia": LA <= -26,
        "Southeastern Australia": (LA < -33.5) & (LO > 135.5),
        "Southwestern Australia": (LA < -30) & (LA < -30 - (LO - 115)),
        "Tasmania": (LA < -39.4) & (LO > 143.5) & (LO < 148.6),
    }


def area_mean(f, lat):
    """Mean over land cells (NaN elsewhere), each weighted by cos(latitude) so cells count by area."""
    w = np.cos(np.deg2rad(lat))[:, None] * np.isfinite(f)
    return float(np.nansum(np.nan_to_num(f) * w) / w.sum()) if w.sum() else float("nan")


def read_year(y):
    """One year of SILO monthly rainfall, averaged into 0.25 degree cells.
    Returns (months present as a list of month numbers, lat, lon, array [month, lat, lon] in mm)."""
    import netCDF4
    path = os.path.join(tempfile.gettempdir(), f"silo_{y}.nc")
    req = urllib.request.Request(SILO.format(y=y), headers={"User-Agent": "aus-climate-drivers (github.com/samuelmarcus-cell/aus-climate-drivers)"})
    with urllib.request.urlopen(req, timeout=300) as r, open(path, "wb") as f:
        f.write(r.read())
    with netCDF4.Dataset(path) as d:
        lat, lon = d.variables["lat"][:].astype(float), d.variables["lon"][:].astype(float)
        g = d.variables["monthly_rain"][:]
        g = np.ma.filled(g.astype(float), np.nan)
        t = d.variables["time"]
        months = [x.month for x in netCDF4.num2date(t[:], t.units, only_use_cftime_datetimes=False)]
    os.remove(path)
    if lat[0] > lat[-1]:                                   # put latitude in ascending order
        lat, g = lat[::-1], g[:, ::-1, :]
    ny, nx = (len(lat) // 5) * 5, (len(lon) // 5) * 5      # 5 x 5 blocks of 0.05 degree = 0.25 degree
    g = g[:, :ny, :nx].reshape(len(months), ny // 5, 5, nx // 5, 5)
    with np.errstate(invalid="ignore"):
        cnt = np.isfinite(g).sum(axis=(2, 4))
        cg = np.where(cnt >= 13, np.nanmean(g, axis=(2, 4)), np.nan)   # a cell needs at least half land
    clat = lat[:ny].reshape(-1, 5).mean(axis=1)
    clon = lon[:nx].reshape(-1, 5).mean(axis=1)
    return months, clat, clon, cg


# ---------------------------------------------------------------------------
# 1. Regional series and the 1991-2020 grid climatology (built once, then extended year by year)
# ---------------------------------------------------------------------------
reg_path = os.path.join(CACHE, "silo_regions.csv")
clim_path = os.path.join(CACHE, "silo_clim_0p25.npz")
reg = pd.read_csv(reg_path, index_col=0, parse_dates=True) if os.path.exists(reg_path) else pd.DataFrame()
have_clim = os.path.exists(clim_path)
last_full = TODAY.year - 1
need = [y for y in range(FIRST, last_full + 1) if reg.empty or (reg.index.year == y).sum() < 12]
if not have_clim:                                          # the climatology needs its 30 years read again
    need = sorted(set(need) | set(range(CLIM[0], CLIM[1] + 1)))
csum, ccount, glat, glon = None, None, None, None
rows = {}
for y in need:
    months, glat, glon, g = read_year(y)
    for k, mth in enumerate(months):
        rows[pd.Timestamp(f"{y}-{mth:02d}-01")] = {n: area_mean(np.where(m, g[k], np.nan), glat)
                                                    for n, m in region_masks(glat, glon).items()}
    if not have_clim and CLIM[0] <= y <= CLIM[1]:
        if csum is None:
            csum, ccount = np.zeros((12,) + g.shape[1:]), np.zeros((12,) + g.shape[1:])
        for k, mth in enumerate(months):
            ok = np.isfinite(g[k])
            csum[mth - 1][ok] += g[k][ok]
            ccount[mth - 1][ok] += 1
    print(f"  SILO {y}: {len(months)} months")
if rows:
    reg = pd.concat([reg, pd.DataFrame.from_dict(rows, orient="index")])
    reg = reg[~reg.index.duplicated(keep="last")].sort_index()
    reg.to_csv(reg_path, float_format="%.2f")
if not have_clim:
    with np.errstate(invalid="ignore"):
        clim = np.where(ccount >= 25, csum / ccount, np.nan)   # at least 25 of the 30 years
    np.savez_compressed(clim_path, lat=glat, lon=glon, clim=clim.astype("float32"))
c = np.load(clim_path)
clat, clon, clim = c["lat"], c["lon"], c["clim"]

# ---------------------------------------------------------------------------
# 2. This year and last year, read fresh every run (SILO revises recent months)
# ---------------------------------------------------------------------------
recent = {}
for y in (TODAY.year - 1, TODAY.year):
    try:
        months, _, _, g = read_year(y)
    except Exception as e:
        print(f"  SILO {y} not available: {e}")
        continue
    for k, mth in enumerate(months):
        if dt.date(y, mth, 1) >= TODAY.replace(day=1):     # the current month is not complete
            continue
        if np.isfinite(g[k]).sum() < 1000:                # an empty grid: not yet published
            continue
        recent[(y, mth)] = g[k]
if not recent:
    raise SystemExit("no recent SILO months")
masks = region_masks(clat, clon)
for (y, mth), g in recent.items():                        # refresh the regional series with these months
    reg.loc[pd.Timestamp(f"{y}-{mth:02d}-01"), list(masks)] = [area_mean(np.where(m, g, np.nan), clat) for m in masks.values()]
reg = reg.sort_index()
reg.to_csv(reg_path, float_format="%.2f")

ly, lm = max(recent)
last = pd.Timestamp(f"{ly}-{lm:02d}-01")
print("  latest complete month", last.strftime("%Y-%m"))


def window_stats(series, n):
    """Total of the n months ending at `last`; % of the 1991-2020 mean for the same months; decile among
    the same months in every complete year since 1900 (1 = driest tenth, 10 = wettest tenth)."""
    s = series.rolling(n).sum()
    s = s[s.index.month == last.month]                     # windows that end in the same calendar month
    s = s[s.index.year >= FIRST + (1 if n > last.month else 0)].dropna()
    now = float(s.loc[last])
    clim_m = float(s[(s.index.year >= CLIM[0]) & (s.index.year <= CLIM[1])].mean())
    past = s[s.index < last]
    below = int((past < now).sum())
    pctile = below / len(past)
    decile = min(10, int(pctile * 10) + 1)
    return {"mm": round(now, 1), "pct": round(100 * now / clim_m), "decile": decile,
            "record": "lowest" if now < past.min() else "highest" if now > past.max() else None,
            "years": f"{past.index.year.min()}–{past.index.year.max()}", "n": int(len(past))}


out_regions = {}
for name in masks:
    ser = reg[name]
    out_regions[name] = {"m1": window_stats(ser, 1), "m3": window_stats(ser, 3), "m12": window_stats(ser, 12)}

# monthly % of the 1991-2020 mean for the last 24 months, per region (for the strip on the page)
mclim = reg[(reg.index.year >= CLIM[0]) & (reg.index.year <= CLIM[1])].groupby(reg[(reg.index.year >= CLIM[0]) & (reg.index.year <= CLIM[1])].index.month).mean()
last24 = reg[reg.index <= last].iloc[-24:]
series = {name: [{"month": i.strftime("%Y-%m"), "mm": round(float(v), 1),
                  "pct": round(100 * float(v) / float(mclim.loc[i.month, name]))}
                 for i, v in last24[name].items()] for name in masks}

# ---------------------------------------------------------------------------
# 3. Map: last three months as % of the 1991-2020 average
# ---------------------------------------------------------------------------
three = [(last - pd.DateOffset(months=k)) for k in (2, 1, 0)]
tot = sum(recent[(t.year, t.month)] for t in three)
cl3 = sum(clim[t.month - 1] for t in three)
with np.errstate(invalid="ignore", divide="ignore"):
    pct = np.where(cl3 > 1, 100 * tot / cl3, np.nan)       # skip cells that average under 1 mm

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import BoundaryNorm, ListedColormap
for w in (400, 600):
    font_manager.fontManager.addfont(os.path.join(HERE, "fonts", f"PublicSans-{w}.ttf"))
plt.rcParams.update({"font.family": "Public Sans", "font.size": 8, "axes.edgecolor": "#8E959D", "axes.linewidth": 0.6,
                     "xtick.color": "#50565E", "ytick.color": "#50565E", "savefig.facecolor": "white"})
levels = [0, 20, 40, 60, 80, 120, 150, 200, 300, 400]      # % of average; 80-120 shown as near average
cmap = ListedColormap(plt.get_cmap("BrBG")(np.linspace(0.05, 0.95, len(levels) + 1)))
cmap = ListedColormap(list(cmap.colors[1:-1]))
cmap.set_under(plt.get_cmap("BrBG")(0.0)); cmap.set_over(plt.get_cmap("BrBG")(1.0))
fig, ax = plt.subplots(figsize=(6.4, 5.2))
LO, LA = np.meshgrid(clon, clat)
im = ax.pcolormesh(clon, clat, pct, cmap=cmap, norm=BoundaryNorm(levels, cmap.N), shading="nearest", rasterized=True)
land = np.isfinite(cl3).astype(float)
ax.contour(clon, clat, land, levels=[0.5], colors=["#6B7178"], linewidths=0.45)
ax.set_xlim(112, 154.5); ax.set_ylim(-44, -10)
ax.set_aspect(1 / math.cos(math.radians(-27)))
for s in ax.spines.values():
    s.set_visible(False)
ax.set_xticks([]); ax.set_yticks([])
cb = fig.colorbar(im, ax=ax, orientation="horizontal", fraction=0.05, pad=0.03, extend="max", ticks=levels)
cb.set_label("% of the 1991–2020 average", color="#50565E")
cb.ax.tick_params(labelsize=7)
cb.outline.set_linewidth(0.4)
lbl = f"{three[0]:%b %Y} – {three[-1]:%b %Y}" if three[0].year != three[-1].year else f"{three[0]:%b}–{three[-1]:%b %Y}"
ax.set_title(f"Rainfall, {lbl}", loc="left", fontsize=10, fontweight=600, color="#14171A")
path = os.path.join(OUT, "maps", "rain3_pct.png")
fig.savefig(path, dpi=170, bbox_inches="tight", pad_inches=0.04)
plt.close(fig)
from PIL import Image
Image.open(path).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)

json.dump({"last_month": last.strftime("%Y-%m"), "three": [t.strftime("%Y-%m") for t in three],
           "map": "maps/rain3_pct.png", "regions": out_regions, "series": series,
           "source": {"name": "SILO (Queensland Government), from Bureau of Meteorology observations",
                      "url": SILO_PAGE, "licence": "CC BY 4.0"},
           "clim": f"{CLIM[0]}–{CLIM[1]}", "made": TODAY.isoformat()},
          open(os.path.join(OUT, "rain_recent.json"), "w"), indent=1)
print("  wrote rain_recent.json and maps/rain3_pct.png;", {n: r["m3"] for n, r in list(out_regions.items())[:2]})
