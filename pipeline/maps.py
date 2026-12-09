"""
Maps for the climate drivers page, drawn from NOAA gridded data.

    python pipeline/maps.py dashboard_data cache

Writes PNG maps to dashboard_data/maps/ and their dates and labels to
dashboard_data/maps.json:

  sst_indopacific.png   7-day mean SST anomaly, Indian and Pacific Oceans (NOAA OISST v2.1),
                        with the Niño 3.4 box, the two IOD poles and the Tasman and Coral Sea boxes
  convergence.png       GPCP rainfall anomaly for the latest month with the SPCZ and ITCZ
                        positions (latitude of maximum rainfall) against their 1991-2020 positions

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
    fig.savefig(os.path.join(OUT, "maps", f"{name}.png"), dpi=170, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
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
if os.path.exists(mask_path):
    m = np.load(mask_path)
    mlat, mlon, land = m["lat"], m["lon"], m["land"]
else:
    mlat, mlon = dap_coord(OL, "lat"), dap_coord(OL, "lon")
    a0, a1 = idx_range(mlat, -50, 35)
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
b0, b1 = idx_range(olat, -45, 32)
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
fig, ax = plt.subplots(figsize=(11, 3.9))
pc = ax.pcolormesh(slon, slat, ssta, cmap=cmap, norm=norm, shading="nearest", zorder=1, rasterized=True)
coast(ax, 30, 290, -42, 30)
frame(ax, 30, 290, -42, 30, 30, 10)
box_vals = {}
for name, (la0, la1, lo0, lo1) in BOXES.items():
    v = box_anom((la0, la1, lo0, lo1))
    box_vals[name] = round(v, 2)
    ax.add_patch(plt.Rectangle((lo0, la0), lo1 - lo0, la1 - la0, fill=False, ec=INK, lw=0.9, zorder=4))
    below = name == "IOD east"
    right = name == "Tasman"
    ax.text(lo1 + 1.2 if right else lo0 + 0.6, (la0 + la1) / 2 if right else (la0 - 1.2) if below else (la1 + 0.8),
            f"{name} {v:+.1f}°C", fontsize=7.5, color=INK, va="center" if right else "top" if below else "bottom",
            ha="left", zorder=5,
            bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85))
cb = fig.colorbar(pc, ax=ax, orientation="horizontal", fraction=0.05, pad=0.1, aspect=50, shrink=0.5,
                  ticks=levels[::2], anchor=(1.0, 0.5))
cb.outline.set_linewidth(0.4)
cb.ax.tick_params(labelsize=7, length=2)
cb.set_label("Sea surface temperature anomaly, °C (1991–2020 base)", fontsize=7.5, color=INK2)
save(fig, "sst_indopacific")
meta["sst"] = {"start": week_start.isoformat(), "end": week_end.isoformat(), "boxes": box_vals,
               "source": "NOAA OISST v2.1, anomaly against the 1991–2020 daily mean"}


# ---------------------------------------------------------------------------
# 2. Convergence zones: GPCP rainfall anomaly and the latitude of maximum rainfall at each longitude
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


def max_lat(field, la0, la1, lo0, lo1):
    yi = (zlat >= la0) & (zlat <= la1)
    xs = [x for x in zlon if lo0 <= x <= lo1]
    ys = []
    for x in xs:
        col = field[yi, list(zlon).index(x)]
        ys.append(np.nan if np.all(np.isnan(col)) else zlat[yi][np.nanargmax(col)])
    return np.array(xs), np.array(ys)


fig, ax = plt.subplots(figsize=(11, 4.6))
an_levels = [-12, -8, -5, -3, -1.5, -0.5, 0.5, 1.5, 3, 5, 8, 12]
an_cmap = ListedColormap(plt.get_cmap("BrBG")(np.linspace(0.04, 0.96, len(an_levels) + 1)))
pc = ax.pcolormesh(zlon, zlat, gp - gl, cmap=an_cmap, norm=BoundaryNorm(an_levels, an_cmap.N, extend="both"),
                   shading="nearest", zorder=1, rasterized=True)
coast(ax, 90, 240, -36, 26, fill=False)
frame(ax, 90, 240, -36, 26, 30, 10)
lines = {}
for name, (la0, la1, lo0, lo1) in {"SPCZ": (-30, 0, 155, 220), "ITCZ": (-25, 15, 110, 150)}.items():
    xs, now = max_lat(gp, la0, la1, lo0, lo1)
    _, nrm = max_lat(gl, la0, la1, lo0, lo1)
    sm = lambda y: np.array([np.nanmean(y[max(0, i - 1):i + 2]) for i in range(len(y))])
    lines_raw = (now, nrm)
    now, nrm = sm(now), sm(nrm)
    ax.plot(xs, nrm, color=INK, lw=1.1, ls=(0, (3, 2)), zorder=5)
    ax.plot(xs, now, color=INK, lw=2.0, zorder=6)
    ax.text(xs[-1] + 1.5, now[-1], name, fontsize=8, fontweight=600, color=INK, va="center", zorder=6,
            bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85))
    lines[name] = {"now": round(float(np.nanmean(lines_raw[0])), 1), "normal": round(float(np.nanmean(lines_raw[1])), 1)}
from matplotlib.lines import Line2D
ax.legend([Line2D([], [], color=INK, lw=2), Line2D([], [], color=INK, lw=1.1, ls=(0, (3, 2)))],
          [f"Latitude of maximum rainfall, {ktime[nk - 1]:%B %Y}", f"1991–2020 {ktime[nk - 1]:%B} normal"],
          loc="lower left", fontsize=7.5, frameon=True, framealpha=0.9, edgecolor="none", borderpad=0.5)
cb = fig.colorbar(pc, ax=ax, orientation="horizontal", fraction=0.05, pad=0.1, aspect=50, shrink=0.5,
                  ticks=an_levels, anchor=(1.0, 0.5))
cb.outline.set_linewidth(0.4)
cb.ax.tick_params(labelsize=6.5, length=2)
cb.set_label("Rainfall anomaly, mm/day (1991–2020 base)", fontsize=7.5, color=INK2)
save(fig, "convergence")
meta["convergence"] = {"month": ktime[nk - 1].strftime("%Y-%m"), "lines": lines,
                       "source": "NOAA GPCP v2.3 monthly, 2.5°; anomaly against the 1991–2020 monthly mean"}

with open(os.path.join(OUT, "maps.json"), "w") as f:
    json.dump(meta, f, indent=1)
print(json.dumps(meta, indent=1))
