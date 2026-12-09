"""
Maps for the climate drivers page, drawn from NOAA gridded data.

    python pipeline/maps.py dashboard_data cache

Writes PNG maps to dashboard_data/maps/ and their dates and labels to
dashboard_data/maps.json:

  drivers_map.png       every driver at a glance: 7-day mean SST anomaly (NOAA OISST v2.1) from the
                        tropics to Antarctica, with each driver labelled where it acts and its latest value
  convergence.png       GPCP rainfall anomaly over the tropical western Pacific, latest month

Coastlines are traced from OISST's own land mask (0.25 degrees), so no map library is needed:
matplotlib draws everything on a plain latitude-longitude grid.
"""
import sys, os, json, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import BoundaryNorm, ListedColormap
import cmocean
from scipy.ndimage import zoom

from dap import dap_coord, dap_grid, idx_range, days_since_1800

OUT = sys.argv[1] if len(sys.argv) > 1 else "dashboard_data"
CACHE = sys.argv[2] if len(sys.argv) > 2 else "cache"
os.makedirs(os.path.join(OUT, "maps"), exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__))

# Type and colours to match the page
for w in (400, 600):
    font_manager.fontManager.addfont(os.path.join(HERE, "fonts", f"PublicSans-{w}.ttf"))
plt.rcParams.update({"font.family": "Public Sans", "font.size": 8, "axes.edgecolor": "#8E959D",
                     "axes.linewidth": 0.6, "xtick.color": "#50565E", "ytick.color": "#50565E",
                     "xtick.major.size": 2.5, "ytick.major.size": 2.5, "xtick.major.width": 0.6,
                     "ytick.major.width": 0.6, "savefig.facecolor": "white",
                     "hatch.color": "#A9AEB4", "hatch.linewidth": 0.5})
INK, INK2, LAND = "#14171A", "#50565E", "#E4E6E9"
meta = {}


def save(fig, name):
    path = os.path.join(OUT, "maps", f"{name}.png")
    fig.savefig(path, dpi=170, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    # The maps use a dozen data colours plus anti-aliased text, so a 256-colour palette looks the same
    # and makes the file a fraction of the size.
    from PIL import Image
    Image.open(path).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)
    print("  map", name)


def lon_label(x, _=None):
    x = x % 360
    return f"{x:.0f}°E" if x <= 180 else f"{360 - x:.0f}°W"


def lat_label(y, _=None):
    return "0°" if y == 0 else f"{abs(y):.0f}°{'S' if y < 0 else 'N'}"


def frame(ax, lon0, lon1, lat0, lat1, dlon, dlat):
    ax.set_xlim(lon0, lon1)
    ax.set_ylim(lat0, lat1)
    ax.set_aspect(1 / np.cos(np.deg2rad((lat0 + lat1) / 2)))   # equal distances at the map's middle latitude
    ax.set_xticks(np.arange(np.ceil(lon0 / dlon) * dlon, lon1 + .1, dlon))
    ax.set_yticks(np.arange(np.ceil(lat0 / dlat) * dlat, lat1 + .1, dlat))
    ax.xaxis.set_major_formatter(lon_label)
    ax.yaxis.set_major_formatter(lat_label)
    ax.grid(color="#FFFFFF", lw=0.4, alpha=0.6)
    ax.set_axisbelow(False)


# ---------------------------------------------------------------------------
# Land mask at 0.25 degrees from one OISST day (NaN = land), cached
# ---------------------------------------------------------------------------
OL = "noaa.oisst.v2.highres/sst.day.mean.ltm.1991-2020.nc"
mask_path = os.path.join(CACHE, "landmask_oisst_0p25.npz")
m = np.load(mask_path) if os.path.exists(mask_path) else None
if m is not None and m["lat"].min() < -74:
    mlat, mlon, land = m["lat"], m["lon"], m["land"]
else:                                               # (re)build: the drivers map reaches the Antarctic coast
    mlat, mlon = dap_coord(OL, "lat"), dap_coord(OL, "lon")
    a0, a1 = idx_range(mlat, -78, 35)
    g = dap_grid(OL, "sst", ["0:0", f"{a0}:{a1}", f"0:{len(mlon) - 1}"])[0]
    mlat, land = mlat[a0:a1 + 1], np.isnan(g)
    np.savez_compressed(mask_path, lat=mlat, lon=mlon, land=land)


def land_on(lat, lon):
    """True where a grid cell centred at (lat, lon) is mostly land in the 0.25 degree mask."""
    yi = np.clip(np.searchsorted(mlat, lat), 1, len(mlat) - 1)
    xi = np.clip(np.searchsorted(mlon, lon % 360), 1, len(mlon) - 1)
    sub = (land[yi - 1][:, xi - 1].astype(int) + land[yi][:, xi].astype(int)
           + land[yi - 1][:, xi].astype(int) + land[yi][:, xi - 1].astype(int))
    return sub >= 2


def coast(ax, lon0, lon1, lat0, lat1, fill=True):
    """Land filled grey with a coastline, traced from the 0.25 degree mask (upsampled to smooth the steps)."""
    yi = (mlat >= lat0 - 1) & (mlat <= lat1 + 1)
    xi = (mlon >= lon0 - 1) & (mlon <= lon1 + 1)
    L = land[np.ix_(yi, xi)].astype(float)
    Lz = zoom(L, 3, order=1)
    la = np.linspace(mlat[yi][0], mlat[yi][-1], Lz.shape[0])
    lo = np.linspace(mlon[xi][0], mlon[xi][-1], Lz.shape[1])
    if fill:
        ax.contourf(lo, la, Lz, levels=[0.5, 1.5], colors=[LAND], zorder=2)
    ax.contour(lo, la, Lz, levels=[0.5], colors=["#6B7178"], linewidths=0.45, zorder=3)


# ---------------------------------------------------------------------------
# 1. Indo-Pacific SST anomaly, mean of the last 7 days (OISST v2.1, anomaly vs 1991-2020 daily mean)
# ---------------------------------------------------------------------------
yr = dt.date.today().year
O = f"noaa.oisst.v2.highres/sst.day.mean.{yr}.nc"
try:
    otime = dap_coord(O, "time")
except Exception:                                   # early January: this year's file may not exist yet
    yr -= 1
    O = f"noaa.oisst.v2.highres/sst.day.mean.{yr}.nc"
    otime = dap_coord(O, "time")
odates = days_since_1800(otime)
olat, olon = dap_coord(O, "lat"), dap_coord(O, "lon")
b0, b1 = idx_range(olat, -74, 32)
c0, c1 = idx_range(olon, 28, 292)
t1 = len(otime) - 1
t0 = max(0, t1 - 6)
sst = dap_grid(O, "sst", [f"{t0}:{t1}", f"{b0}:2:{b1}", f"{c0}:2:{c1}"])
doys = [min(d.timetuple().tm_yday - 1, 364) for d in odates[t0:t1 + 1]]
ltm = np.stack([dap_grid(OL, "sst", [f"{k}:{k}", f"{b0}:2:{b1}", f"{c0}:2:{c1}"])[0] for k in doys])
ssta = np.nanmean(sst - ltm, axis=0)
slat, slon = olat[b0:b1 + 1:2], olon[c0:c1 + 1:2]
week_end = odates[t1].date()
week_start = odates[t0].date()

BOXES = {"Niño 3.4": (-5, 5, 190, 240), "IOD west": (-10, 10, 50, 70), "IOD east": (-10, 0, 90, 110),
         "Tasman": (-45, -30, 150, 165), "Coral": (-25, -10, 147, 160)}


def box_anom(b):
    la0, la1, lo0, lo1 = b
    yi = (slat >= la0) & (slat <= la1)
    xi = (slon >= lo0) & (slon <= lo1)
    sub = ssta[np.ix_(yi, xi)]
    w = np.cos(np.deg2rad(slat[yi]))[:, None] * np.ones(sub.shape)
    ok = ~np.isnan(sub)
    return float(np.sum(np.where(ok, sub, 0) * w) / np.sum(np.where(ok, w, 0)))


levels = np.arange(-3, 3.01, 0.5)
cmap = cmocean.cm.balance
norm = BoundaryNorm(levels, cmap.N, extend="both")
box_vals = {name: round(box_anom(b), 2) for name, b in BOXES.items()}

# ---- Drivers at a glance: every driver drawn where it acts, labelled with this week's indicator ----
# Values come from the pipeline's outputs (status.json, outlooks.json, mjo_daily.json in the same folder),
# so this step runs after drivers_pipeline.py and outlooks.py.
def jload(name):
    path = os.path.join(OUT, name)
    return json.load(open(path)) if os.path.exists(path) else {}


ST = {r["index"]: r for r in jload("status.json").get("rows", [])}
OUTL = jload("outlooks.json")
MJO = jload("mjo_daily.json").get("rows", [])
WARM_T, COOL_T = "#9A2E1C", "#1F4E8C"


def colour(state):
    if any(w in state for w in ("El Niño", "Positive", "Warmer", "warm", "Above positive")):
        return WARM_T
    if any(w in state for w in ("La Niña", "Negative", "Cooler", "cool", "Below negative", "broken down")):
        return COOL_T
    return INK


def sgn(v, nd=2):
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{nd}f}"


def mon(iso):
    return dt.date.fromisoformat(iso[:10]).strftime("%b")


def label(ax, x, y, title, lines, col, target=None, ha="left"):
    """A driver label: bold name, then value lines in the state's colour; optional leader line to target."""
    txt = ax.text(x, y, title, fontsize=8.5, fontweight=600, color=INK, ha=ha, va="bottom", zorder=8,
                  bbox=dict(boxstyle="square,pad=0.3", fc="white", ec="none", alpha=0.9))
    ax.text(x, y - 0.6, "\n".join(lines), fontsize=7.5, color=col, ha=ha, va="top", zorder=8, linespacing=1.35,
            bbox=dict(boxstyle="square,pad=0.3", fc="white", ec="none", alpha=0.9))
    if target:
        ax.annotate("", xy=target, xytext=(x + (2 if ha == "left" else -2), y), zorder=7,
                    arrowprops=dict(arrowstyle="-", color=INK, lw=0.6, shrinkA=0, shrinkB=0))


fig, ax = plt.subplots(figsize=(12, 5.6))
pc = ax.pcolormesh(slon, slat, ssta, cmap=cmap, norm=norm, shading="nearest", zorder=1, rasterized=True)
coast(ax, 30, 290, -70, 30)
frame(ax, 30, 290, -70, 30, 30, 15)
for name, (la0, la1, lo0, lo1) in BOXES.items():
    ax.add_patch(plt.Rectangle((lo0, la0), lo1 - lo0, la1 - la0, fill=False, ec=INK, lw=1.0, zorder=4))

# ENSO
n34 = ST.get("Relative Niño 3.4, weekly")
roni = next((r for k, r in ST.items() if k.startswith("RONI")), None)
if n34:
    label(ax, 190, 17, "ENSO", [f"Relative Niño 3.4 {sgn(n34['value'])} °C, week to {dt.date.fromisoformat(n34['as_of']):%-d %b}",
                               f"{n34['state'].replace(' levels', '')}" + (f"; RONI {sgn(roni['value'])} °C ({roni['index'][6:9]})" if roni else "")],
          colour(n34["state"]), target=(215, 5))
# SOI: Darwin to Tahiti
bsoi = (OUTL.get("bom_soi") or {}).get("rows", [])
soi_txt = (f"SOI {sgn(bsoi[-1]['soi'], 1)} (Bureau, {mon(bsoi[-1]['date'])})", "El Niño-like" if bsoi[-1]["soi"] <= -7 else "La Niña-like" if bsoi[-1]["soi"] >= 7 else "Neutral") if bsoi else None
if not soi_txt and "SOI (standardised)" in ST:
    r = ST["SOI (standardised)"]
    soi_txt = (f"SOI {sgn(r['value'], 1)} std (CPC, {mon(r['as_of'])})", r["state"])
ax.plot([130.85, 210.43], [-12.46, -17.55], color=INK, lw=0.8, ls=(0, (2, 2)), zorder=5)
ax.plot([130.85, 210.43], [-12.46, -17.55], "o", ms=3.5, color=INK, zorder=6)
ax.text(131.5, -14.2, "Darwin", fontsize=7, color=INK, va="top", zorder=6)
ax.text(209.5, -19.2, "Tahiti", fontsize=7, color=INK, va="top", ha="right", zorder=6)
if soi_txt:
    label(ax, 214, -21, "Southern Oscillation", list(soi_txt), colour(soi_txt[1]), target=(210.43, -17.55))
# IOD
dmi = ST.get("DMI weekly")
dmim = ST.get("DMI monthly")
if dmi:
    label(ax, 36, 25, "Indian Ocean Dipole", [f"DMI {sgn(dmi['value'])} °C, week to {dt.date.fromisoformat(dmi['as_of']):%-d %b}",
                                              (dmi["state"] + (f"; {mon(dmim['as_of'])} {sgn(dmim['value'])} °C" if dmim else ""))],
          colour(dmi["state"]), target=(56, 10))
    ax.annotate("", xy=(100, 0), xytext=(84, 25 - 0.6), zorder=7, arrowprops=dict(arrowstyle="-", color=INK, lw=0.6))
# MJO: convection marker at the current phase's longitude, moving east
if MJO:
    lon_of = {1: 35, 2: 70, 3: 90, 4: 115, 5: 130, 6: 150, 7: 165, 8: 200}
    ph, amp = MJO[-1]["phase"], MJO[-1]["amp"]
    x0 = lon_of.get(ph, 120)
    from matplotlib.patches import Ellipse
    ax.add_patch(Ellipse((x0, 0), 26, 12, fc="white", ec=INK, lw=0.9, alpha=0.55 if amp >= 1 else 0.3,
                         ls="-" if amp >= 1 else (0, (3, 2)), zorder=5))
    ax.annotate("", xy=(x0 + 20, 0), xytext=(x0 + 9, 0), zorder=6, arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.0))
    label(ax, 116, 24, "Madden–Julian Oscillation", [f"Phase {ph}, {'active' if amp >= 1 else 'weak'} (amplitude {amp:.2f})",
                                                         f"to {dt.date.fromisoformat(MJO[-1]['date']):%-d %b}; moves east"], INK, target=(x0 - 6, 5))
# Seas around Australia (monthly ERSSTv6 box means)
SEAS = {"Coral Sea SST": ("Coral", 160.8, -17.5, "left"), "Tasman Sea SST": ("Tasman", 165.8, -37.5, "left"),
        "NW Australian seas SST": ("NW seas", 109, -14, "right"), "SE Indian Ocean SST": ("SE Indian", 107.5, -37.5, "center")}
SEABOX = {"NW seas": (-20, -10, 110, 130), "SE Indian": (-35, -20, 100, 115)}
for name, (la0, la1, lo0, lo1) in SEABOX.items():
    ax.add_patch(plt.Rectangle((lo0, la0), lo1 - lo0, la1 - la0, fill=False, ec=INK, lw=0.8, ls=(0, (3, 2)), zorder=4))
for key, (short, x, y, ha) in SEAS.items():
    r = ST.get(key)
    if r:
        ax.text(x, y, f"{short} {sgn(r['value'])} °C ({mon(r['as_of'])})", fontsize=7.5, color=colour(r["state"]), ha=ha, va="center", zorder=8,
                bbox=dict(boxstyle="square,pad=0.25", fc="white", ec="none", alpha=0.9))
# SAM: westerly belt, drawn further south when SAM is positive (position schematic, sign from the index)
sam = ST.get("SAM / AAO, monthly mean")
if sam:
    yb = -50 - 4 * max(-1.5, min(1.5, sam["value"]))
    for x in range(40, 290, 28):
        ax.annotate("", xy=(x + 20, yb), xytext=(x, yb), zorder=6,
                    arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", color="#3B4148", lw=2.2, alpha=0.75))
    label(ax, 34, -36, "Southern Annular Mode", [f"{sgn(sam['value'])} ({mon(sam['as_of'])} mean)",
                                                ("westerlies held south" if sam["value"] > 0.5 else "westerlies further north" if sam["value"] < -0.5 else "near normal")],
          colour(sam["state"] if abs(sam["value"]) >= 1 else ("Positive" if sam["value"] > 0.5 else "Negative" if sam["value"] < -0.5 else "")),
          target=(48, yb + 1))
# Polar vortex (stratosphere)
vx = OUTL.get("vortex_u60_10", {}).get("rows", [])
obs = [r for r in vx if r["u"] is not None and not r["fcst"]]
if obs:
    o = obs[-1]
    st = "broken down for the season" if o["u"] < 0 else ("strong" if o["u"] > o["p90"] else "weak" if o["u"] < o["p10"] else "near normal")
    label(ax, 196, -58.5, "Stratospheric polar vortex", [f"60°S, 10 hPa wind {sgn(o['u'], 1)} m/s ({dt.date.fromisoformat(o['date']):%-d %b})",
                                                       f"{st}; normal {sgn(o['mean'], 1)} m/s"],
          COOL_T if o["u"] < o["p10"] or o["u"] < 0 else WARM_T if o["u"] > o["p90"] else INK)

cb = fig.colorbar(pc, ax=ax, orientation="horizontal", fraction=0.04, pad=0.08, aspect=50, shrink=0.45,
                  ticks=levels[::2], anchor=(1.0, 0.5))
cb.outline.set_linewidth(0.4)
cb.ax.tick_params(labelsize=7, length=2)
cb.set_label(f"Sea surface temperature anomaly, {week_start:%-d}–{week_end:%-d %b %Y}, °C (1991–2020 base)", fontsize=7.5, color=INK2)
save(fig, "drivers_map")
meta["sst"] = {"start": week_start.isoformat(), "end": week_end.isoformat(), "boxes": box_vals,
               "source": "NOAA OISST v2.1, anomaly against the 1991–2020 daily mean"}


# ---------------------------------------------------------------------------
# 2. Tropical rainfall: GPCP rainfall anomaly over the Maritime Continent and western Pacific
# ---------------------------------------------------------------------------
GP, GPL = "gpcp/precip.mon.mean.nc", "gpcp/precip.mon.ltm.1991-2020.nc"
klat, klon = dap_coord(GP, "lat"), dap_coord(GP, "lon")
ktime = days_since_1800(dap_coord(GP, "time"))
k0, k1 = idx_range(klat, -37.5, 27.5)
l0, l1 = idx_range(klon, 88, 242)
nk = len(ktime)
gp = dap_grid(GP, "precip", [f"{nk - 1}:{nk - 1}", f"{k0}:{k1}", f"{l0}:{l1}"])[0]
mo = ktime[nk - 1].month
gl = dap_grid(GPL, "precip", [f"{mo - 1}:{mo - 1}", f"{k0}:{k1}", f"{l0}:{l1}"])[0]
zlat, zlon = klat[k0:k1 + 1], klon[l0:l1 + 1]


fig, ax = plt.subplots(figsize=(11, 4.6))
an_levels = [-12, -8, -5, -3, -1.5, -0.5, 0.5, 1.5, 3, 5, 8, 12]
an_cmap = ListedColormap(plt.get_cmap("BrBG")(np.linspace(0.04, 0.96, len(an_levels) + 1)))
pc = ax.pcolormesh(zlon, zlat, gp - gl, cmap=an_cmap, norm=BoundaryNorm(an_levels, an_cmap.N, extend="both"),
                   shading="nearest", zorder=1, rasterized=True)
coast(ax, 90, 240, -36, 26, fill=False)
frame(ax, 90, 240, -36, 26, 30, 10)
cb = fig.colorbar(pc, ax=ax, orientation="horizontal", fraction=0.05, pad=0.1, aspect=50, shrink=0.5,
                  ticks=an_levels, anchor=(1.0, 0.5))
cb.outline.set_linewidth(0.4)
cb.ax.tick_params(labelsize=6.5, length=2)
cb.set_label("Rainfall anomaly, mm/day (1991–2020 base)", fontsize=7.5, color=INK2)
save(fig, "convergence")
meta["convergence"] = {"month": ktime[nk - 1].strftime("%Y-%m"),
                       "source": "NOAA GPCP v2.3 monthly, 2.5°; anomaly against the 1991–2020 monthly mean"}

with open(os.path.join(OUT, "maps.json"), "w") as f:
    json.dump(meta, f, indent=1)
print(json.dumps(meta, indent=1))
