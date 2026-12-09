"""
Australian climate drivers dashboard - data pipeline
=====================================================
Downloads public climate-driver indices and gridded data from NOAA (CPC and PSL),
computes indices and rainfall composites, and writes one JSON file per dataset
({rows, meta}) into the output folder given as the first argument.

    python pipeline/drivers_pipeline.py dashboard_data [cache_folder]

Gridded data are reduced straight away to small monthly (or daily) series, such as a box-mean SST or a
regional rainfall total, and those series are cached as CSV files in cache_folder (default: cache/).
Later runs download only the months that are new, plus the last REFRESH_MONTHS cached months, because
NOAA revises recent months. Deleting the cache folder forces a full rebuild (about 25 minutes).

Needs only Python's standard library plus numpy and pandas.
Every download is a plain read-only HTTPS GET.

Sources
  NOAA CPC : RONI and relative Nino3.4 (official ENSO indices), weekly OISST Nino indices, ONI, SOI, AAO (SAM)
  NOAA PSL : ERSSTv6 (monthly IOD/DMI, seas around Australia, tropical mean, relative-index scaling),
             OISST v2.1 daily (weekly IOD and weekly relative Nino3.4), real-time OMI (ROMI, for the MJO),
             GPCP v2.3 monthly precipitation (SPCZ and ITCZ positions),
             PREC/L 0.5 deg land precipitation, GHCN-CAMS 0.5 deg land air temperature
"""
import sys, os, re, json, math, datetime as dt, urllib.request
import numpy as np
import pandas as pd

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
CACHE = sys.argv[2] if len(sys.argv) > 2 else "cache"
os.makedirs(OUT, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)
REFRESH_MONTHS = 6                       # recent months re-downloaded every run, to pick up NOAA's revisions
REFRESH_DAYS = 10                        # the same for daily OISST
NOW = dt.datetime.now(dt.timezone.utc)
CLIM = (1991, 2020)                      # base period for every anomaly computed here
from dap import THREDDS, get, dap_coord, dap_grid, idx_range, days_since_1800, hours_since_1800
CODE = open(__file__).read()             # stored with every output, so each number's code travels with it


# ---------------------------------------------------------------------------
# Download helpers
# ---------------------------------------------------------------------------
def area_mean(field, lat):
    """cos(latitude)-weighted mean over the last two axes (lat, lon), ignoring NaN."""
    w = np.cos(np.deg2rad(lat))[:, None] * np.ones(field.shape[-1])[None, :]
    w = np.broadcast_to(w, field.shape)
    ok = ~np.isnan(field)
    return np.nansum(field * w, axis=(-2, -1)) / np.sum(np.where(ok, w, 0), axis=(-2, -1))


def monthly_anom(s):
    """Anomaly of a monthly series (DatetimeIndex) from its 1991-2020 calendar-month means."""
    base = s[(s.index.year >= CLIM[0]) & (s.index.year <= CLIM[1])]
    clim = base.groupby(base.index.month).mean()
    return s - clim.reindex(s.index.month).values


def rnd(x, n=2):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


# ---------------------------------------------------------------------------
# Cache: gridded data reduced to named series, stored as CSV, refreshed incrementally
# ---------------------------------------------------------------------------
def cached_series(key, ds, var, dates, first, spatial, reducer, chunk, refresh):
    """Series that `reducer` makes from var[t, spatial...], for every time step from `first` on.

    dates   : DatetimeIndex of the dataset's whole time axis
    spatial : index-range strings for the dimensions after time (e.g. ["10:30", "5:60"])
    reducer : function(grid[t, ...]) -> dict of named values for each time step
    Time steps already in CACHE/key.csv are reused, except the last `refresh` of them (re-downloaded,
    because recent values are revised); only those and newer steps are downloaded.
    """
    path = os.path.join(CACHE, f"{key}.csv")
    old = pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip") if os.path.exists(path) else None
    start = first
    if old is not None and len(old):
        keep = old.index if refresh == 0 else old.index[:-refresh] if len(old) > refresh else old.index[:0]
        start = max(first, int(np.searchsorted(dates, keep[-1])) + 1) if len(keep) else first
        old = old.loc[keep]
    rows = {}
    for s0 in range(start, len(dates), chunk):
        s1 = min(s0 + chunk - 1, len(dates) - 1)
        g = dap_grid(ds, var, [f"{s0}:{s1}"] + spatial)
        for k in range(g.shape[0]):
            rows[dates[s0 + k]] = reducer(g[k])
    new = pd.DataFrame.from_dict(rows, orient="index")
    out = pd.concat([old, new]) if old is not None and len(old) else new
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out.to_csv(path)
    print(f"  {key}: {len(new)} step(s) downloaded, {len(out)} in cache")
    return out


def box_mean(grid, lat, lon, latlo, lathi, lonlo, lonhi):
    yi = (lat >= latlo) & (lat <= lathi)
    xi = (lon >= lonlo) & (lon <= lonhi)
    return float(area_mean(grid[yi][:, xi], lat[yi]))


written = {}


def write(name, rows, inputs):
    meta = [{"label": "drivers_pipeline.py", "value": CODE, "type": "code", "lang": "python"},
            {"label": "Input", "value": inputs},
            {"label": "Built", "value": NOW.strftime("%Y-%m-%d %H:%M UTC")}]
    with open(os.path.join(OUT, f"{name}.json"), "w") as f:
        json.dump({"rows": rows, "meta": meta}, f, allow_nan=False)
    written[name] = len(rows)


# ---------------------------------------------------------------------------
# 1. ENSO: weekly Nino SST anomalies (CPC, OISST, 1991-2020 base)
# ---------------------------------------------------------------------------
U_WEEK = "https://www.cpc.ncep.noaa.gov/data/indices/wksst9120.for"
rows = []
for line in get(U_WEEK).splitlines():
    m = re.match(r"\s(\d{2}[A-Z]{3}\d{4})\s+(.*)", line)
    if not m:
        continue
    nums = re.findall(r"-?\d+\.\d", m.group(2))          # SST, SSTA pairs, glued when negative
    d = dt.datetime.strptime(m.group(1), "%d%b%Y").date()
    rows.append({"date": d.isoformat(), "nino12": float(nums[1]), "nino3": float(nums[3]),
                 "nino34": float(nums[5]), "nino4": float(nums[7])})
week = pd.DataFrame(rows)
write("nino_weekly", rows[-156:], U_WEEK + " (last 156 weeks)")

# ONI (CPC, ERSSTv5, 3-month running mean, centred 30-year base periods)
U_ONI = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
SEAS = ["DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"]
oni = []
for line in get(U_ONI).splitlines()[1:]:
    p = line.split()
    if len(p) == 4:
        mid = SEAS.index(p[0]) + 1                    # centre month of the season, 1..12
        oni.append({"season": p[0], "year": int(p[1]), "date": f"{p[1]}-{mid:02d}-15", "oni": float(p[3])})
write("oni", oni, U_ONI + " (traditional index, kept for comparison; NOAA's official index is RONI since Feb 2026)")
oni_df = pd.DataFrame(oni)

# RONI: NOAA's official ENSO index since 1 Feb 2026 (L'Heureux et al. 2024, doi:10.1175/JCLI-D-23-0406.1).
# Relative Nino3.4 = Nino3.4 anomaly minus the 20S-20N tropical-mean SST anomaly, rescaled to the
# traditional index's variance. It removes background ocean warming from the ENSO signal.
U_RONI = "https://www.cpc.ncep.noaa.gov/data/indices/RONI.ascii.txt"
U_RN34 = "https://www.cpc.ncep.noaa.gov/data/indices/Rnino34.ascii.txt"
roni = []
for line in get(U_RONI).splitlines()[1:]:
    p = line.split()
    if len(p) == 3 and p[0] in SEAS:
        roni.append({"season": p[0], "year": int(p[1]), "date": f"{p[1]}-{SEAS.index(p[0]) + 1:02d}-15", "roni": float(p[2])})
write("roni", roni, U_RONI)
roni_df = pd.DataFrame(roni)
rn34 = []
for line in get(U_RN34).splitlines()[1:]:
    p = line.split()
    if len(p) == 3:
        rn34.append({"date": f"{int(p[0])}-{int(p[1]):02d}-15", "rnino34": float(p[2])})

# ---------------------------------------------------------------------------
# 2. SOI (CPC, standardised Tahiti minus standardised Darwin, monthly)
# ---------------------------------------------------------------------------
U_SOI = "https://www.cpc.ncep.noaa.gov/data/indices/soi"
txt = get(U_SOI).split("STANDARDIZED")[1]
soi = []
for line in txt.splitlines():
    if line[:4].isdigit():
        vals = re.findall(r"-?\d+\.\d", line[4:])
        for mth, v in enumerate(vals, 1):
            if float(v) > -999:
                soi.append({"date": f"{line[:4]}-{mth:02d}-15", "soi": float(v)})
write("soi", soi, U_SOI + " (standardized data section)")

# ---------------------------------------------------------------------------
# 3. SST indices from ERSSTv6 (monthly): IOD (DMI), seas around Australia, tropical mean
#    (ERSSTv5 was retired by NOAA/NCEI in June 2026; v6: Huang et al. 2025, doi:10.1175/JCLI-D-23-0707.1)
# ---------------------------------------------------------------------------
E = "noaa.ersst.v6/sst.mnmean.nc"
elat, elon, etime = dap_coord(E, "lat"), dap_coord(E, "lon"), dap_coord(E, "time")
edates = pd.DatetimeIndex(days_since_1800(etime))
t0 = int(np.searchsorted(edates, pd.Timestamp("1950-01-01")))
BOXES = {   # name: (lat south, lat north, lon west, lon east), degrees east 0-360
    "dmi_w": (-10, 10, 50, 70), "dmi_e": (-10, 0, 90, 110),                        # Saji et al. (1999)
    "coral": (-25, -10, 147, 160), "tasman": (-45, -30, 150, 165), "nwaus": (-20, -10, 110, 130),
    "seind": (-35, -20, 100, 115),
    "tropics": (-20, 20, 0, 360), "n34": (-5, 5, 190, 240),                       # relative-index pieces
    "tpi_r1": (25, 45, 140, 215), "tpi_r2": (-10, 10, 170, 270), "tpi_r3": (-50, -15, 150, 200),   # Henley et al. 2015
}
la0, la1 = idx_range(elat, -50, 46)
elat_s = elat[la0:la1 + 1]
raw = cached_series("ersst_boxes", E, "sst", edates, t0, [f"{la0}:{la1}", f"0:{len(elon) - 1}"],
                    lambda g: {k: box_mean(g, elat_s, elon, *b) for k, b in BOXES.items()}, chunk=120,
                    refresh=REFRESH_MONTHS)
raw = raw.loc[raw.index >= edates[t0]]
sdates = raw.index
A = {k: monthly_anom(raw[k]) for k in BOXES}            # anomalies from 1991-2020

dmi = A["dmi_w"] - A["dmi_e"]
seas = {k: A[k] for k in ("coral", "tasman", "nwaus", "seind", "tropics")}
dmi_rows = [{"date": d.strftime("%Y-%m-15"), "dmi": rnd(v)} for d, v in dmi.items() if not np.isnan(v)]
write("dmi_monthly", dmi_rows, f"{THREDDS}{E} (ERSSTv6; DMI = 50-70E,10S-10N minus 90-110E,10S-0; anomalies vs 1991-2020)")

# Relative-index scaling factor S per calendar month: sd(Nino3.4) / sd(Nino3.4 - tropics), 1950-2020
# (L'Heureux et al. 2024), checked against NOAA CPC's own monthly relative Nino3.4.
n34, trop = A["n34"], A["tropics"]
fit = (sdates.year >= 1950) & (sdates.year <= 2020)
S = {m: float(n34[fit & (sdates.month == m)].std() / (n34 - trop)[fit & (sdates.month == m)].std()) for m in range(1, 13)}
rel_check = (n34 - trop) * np.array([S[m] for m in sdates.month])
cpc_rel = pd.Series([r["rnino34"] for r in rn34], index=pd.to_datetime([r["date"] for r in rn34])).reindex(
    pd.to_datetime(sdates.strftime("%Y-%m-15")))
both = ~np.isnan(cpc_rel.values) & ~np.isnan(rel_check.values)
print("relative Nino3.4 vs CPC Rnino34: r = %.3f, mean abs diff = %.2f C" % (
    np.corrcoef(rel_check.values[both], cpc_rel.values[both])[0, 1], np.mean(np.abs(rel_check.values[both] - cpc_rel.values[both]))))

seas_rows = [{"date": d.strftime("%Y-%m-15"), **{k: rnd(seas[k][d]) for k in seas}} for d in sdates if d.year >= 1979]
write("seas_monthly", seas_rows, f"{THREDDS}{E} (ERSSTv6 area means, anomalies vs 1991-2020; 'tropics' = 20S-20N mean)")

# Interdecadal Pacific Oscillation, Tripole Index (Henley et al. 2015, doi:10.1007/s00382-015-2525-1):
# TPI = SSTA(10S-10N, 170E-90W) - 0.5 x [SSTA(25-45N, 140E-145W) + SSTA(50-15S, 150E-160W)].
# The IPO modulates how strongly ENSO affects Australia (Power et al. 1999, doi:10.1007/s003820050284).
tpi = A["tpi_r2"] - 0.5 * (A["tpi_r1"] + A["tpi_r3"])
# Henley et al. low-pass the TPI with a 13-year Chebyshev filter; a centred 13-year running mean is used here
tpi_lp = tpi.rolling(156, center=True, min_periods=120).mean()
try:   # compare with NOAA PSL's TPI (ERSSTv5, 1971-2000 base) to check the calculation
    psl = []
    for line in get("https://psl.noaa.gov/data/timeseries/IPOTPI/tpi.timeseries.ersstv5.data").splitlines()[1:]:
        p = line.split()
        if len(p) == 13 and p[0].isdigit():
            psl += [(pd.Timestamp(f"{p[0]}-{m:02d}-01"), float(v)) for m, v in enumerate(p[1:], 1) if float(v) > -90]
    pslser = pd.Series(dict(psl))
    common = tpi.index.intersection(pslser.index)
    print("TPI vs NOAA PSL TPI: r = %.3f" % np.corrcoef(tpi[common], pslser[common])[0, 1])
except Exception as e:
    print("TPI check skipped:", e)
tpi_rows = [{"date": d.strftime("%Y-%m-15"), "tpi": rnd(tpi[d]), "tpi_13yr": rnd(tpi_lp[d])} for d in sdates]
write("ipo_tpi", tpi_rows, f"{THREDDS}{E} (ERSSTv6; Henley et al. 2015 tripole index; anomalies vs 1991-2020; "
      "tpi_13yr = centred 13-year running mean)")

rn34_rows = [{"date": r["date"], "rnino34": r["rnino34"]} for r in rn34]
write("rnino34_monthly", rn34_rows, U_RN34 + " (NOAA CPC monthly relative Nino3.4, ERSST)")

# ---------------------------------------------------------------------------
# 4. Weekly IOD from OISST v2.1 daily (0.25 deg, sampled every 1 deg), 1991-2020 daily climatology
# ---------------------------------------------------------------------------
OL = "noaa.oisst.v2.highres/sst.day.mean.ltm.1991-2020.nc"
OBOX = {"dmi_w": ((-10, 10, 50, 70), 4), "dmi_e": ((-10, 0, 90, 110), 4),        # (box, grid step: 4 = 1 deg)
        "n34": ((-5, 5, 190, 240), 4), "tropics": ((-20, 20, 0, 360), 8)}        # tropics sampled every 2 deg


def oisst_daily(ds, key, refresh):
    """Daily OISST box means for one file, cached; the four boxes come from one 50S-50N request per chunk."""
    olat, olon, otime = dap_coord(ds, "lat"), dap_coord(ds, "lon"), dap_coord(ds, "time")
    a0, a1 = idx_range(olat, -21, 21)
    lat_s, lon_s = olat[a0:a1 + 1:4], olon[::4]       # every 4th point = 1 deg
    if ds == OL:   # the climatology's time axis is in year 1, which pandas cannot hold: label it as 2001's days
        dates = pd.date_range("2001-01-01", periods=len(otime), freq="D")
    else:
        dates = pd.DatetimeIndex(days_since_1800(otime))

    def red(g):   # g is the 1-deg sample; the tropics box uses every second of its points (2 deg)
        out = {}
        for k, (b, step) in OBOX.items():
            if step == 8:
                out[k] = box_mean(g[::2, ::2], lat_s[::2], lon_s[::2], *b)
            else:
                out[k] = box_mean(g, lat_s, lon_s, *b)
        return out
    return cached_series(key, ds, "sst", dates, 0, [f"{a0}:4:{a1}", f"0:4:{len(olon) - 1}"], red, chunk=30,
                         refresh=refresh)


ltm = oisst_daily(OL, "oisst_ltm_1991_2020", refresh=0)          # fixed climatology: downloaded once
daily = []
for yr in (NOW.year - 1, NOW.year):
    try:
        # a finished year needs no refresh once cached; the current year re-reads its last REFRESH_DAYS days
        daily.append(oisst_daily(f"noaa.oisst.v2.highres/sst.day.mean.{yr}.nc", f"oisst_{yr}",
                                 refresh=REFRESH_DAYS if yr == NOW.year else 0))
    except Exception as e:                                         # early January: this year's file may not exist yet
        print(f"  OISST {yr} skipped: {e}")
od = pd.concat(daily)
od = od[~od.index.duplicated(keep="last")].sort_index()
clim = ltm.reset_index(drop=True)                                  # row k = day of year k + 1 (365 days)
doy = np.minimum(od.index.dayofyear - 1, 364)
oa = pd.DataFrame({k: od[k].values - clim[k].values[doy] for k in OBOX}, index=od.index)   # daily anomalies


def weekly(daily_series):
    wk = daily_series.resample("W-SUN", label="right", closed="right")   # weeks ending Sunday, as BoM reports
    return wk.mean()[wk.count() == 7]                                    # full weeks only


cutoff = od.index[-1] - pd.Timedelta(days=371)                     # show the last 52 full weeks
dmi_w = weekly(oa["dmi_w"] - oa["dmi_e"])
dmi_w = dmi_w[dmi_w.index > cutoff]
write("dmi_weekly", [{"date": d.date().isoformat(), "dmi": rnd(v)} for d, v in dmi_w.items()],
      f"{THREDDS}{OL} and the daily OISST v2.1 files; weekly means of daily DMI, weeks ending Sunday (last 52 weeks)")

# Weekly relative Nino3.4 (the index BoM uses operationally since Sep 2025): Nino3.4 minus the 20S-20N
# tropical mean, times the ERSSTv6 scaling factor S for that calendar month.
rel_d = (oa["n34"] - oa["tropics"]) * np.array([S[m] for m in oa.index.month])
rel_w, n34_w = weekly(rel_d), weekly(oa["n34"])
rel_w = rel_w[rel_w.index > cutoff]
write("rnino34_weekly", [{"date": d.date().isoformat(), "rnino34": rnd(rel_w[d]), "nino34": rnd(n34_w[d])} for d in rel_w.index],
      f"{THREDDS}{OL} and the daily OISST v2.1 files; relative = S x (Nino3.4 - 20S-20N mean), S from ERSSTv6 per "
      f"calendar month ({', '.join(f'{v:.2f}' for v in S.values())}); weeks ending Sunday (last 52 weeks)")

# ---------------------------------------------------------------------------
# 5. SAM: CPC Antarctic Oscillation index (monthly, standardised, 700 hPa height)
# ---------------------------------------------------------------------------
U_AAO = "https://www.cpc.ncep.noaa.gov/products/precip/CWlink/daily_ao_index/aao/monthly.aao.index.b79.current.ascii"
sam = []
for line in get(U_AAO).splitlines():
    p = line.split()
    if len(p) == 3:
        sam.append({"date": f"{int(p[0])}-{int(p[1]):02d}-15", "sam": round(float(p[2]), 2)})
write("sam_monthly", sam, U_AAO)
sam_s = pd.Series([r["sam"] for r in sam], index=pd.to_datetime([r["date"] for r in sam]))

# ---------------------------------------------------------------------------
# 6. MJO: real-time OMI (ROMI, NOAA PSL), shown in RMM convention:
#    RMM1-equivalent = PC2, RMM2-equivalent = -PC1 (Kiladis et al. 2014)
# ---------------------------------------------------------------------------
U_ROMI = "https://psl.noaa.gov/mjo/mjoindex/romi.cpcolr.1x.txt"
mjo = []
for line in get(U_ROMI).splitlines()[-120:]:
    p = line.split()
    if len(p) >= 7:
        x, y = float(p[5]), -float(p[4])
        ang = math.degrees(math.atan2(y, x))
        phase = int((ang + 180) // 45) + 1
        mjo.append({"date": f"{int(p[0])}-{int(p[1]):02d}-{int(p[2]):02d}", "rmm1": round(x, 3), "rmm2": round(y, 3),
                    "amp": round(float(p[6]), 3), "phase": phase})
write("mjo_daily", mjo, U_ROMI + " (last 120 days)")

# ---------------------------------------------------------------------------
# 8. Australian rainfall: PREC/L 0.5 deg land precipitation (mm/day monthly means)
# ---------------------------------------------------------------------------
PR = "precl/0.5deg/precip.mon.mean.0.5x0.5.nc"


def region_masks(lat, lon):
    LA, LO = np.meshgrid(lat, lon, indexing="ij")
    return {   # approximations of Bureau of Meteorology regions
        "Australia": np.ones_like(LA, bool),
        "Northern Australia": LA > -26,
        "Southern Australia": LA <= -26,
        "Southeastern Australia": (LA < -33.5) & (LO > 135.5),
        "Southwestern Australia": (LA < -30) & (LA < -30 - (LO - 115)),
        "Tasmania": (LA < -39.4) & (LO > 143.5) & (LO < 148.6),
    }


def regional(ds, var, first_year, key):
    lat, lon, tm = dap_coord(ds, "lat"), dap_coord(ds, "lon"), dap_coord(ds, "time")
    dates = pd.DatetimeIndex(hours_since_1800(tm))
    a0, a1 = idx_range(lat, -44, -10.5)
    b0, b1 = idx_range(lon, 112, 154)
    gl, gn = lat[a0:a1 + 1], lon[b0:b1 + 1]
    masks = region_masks(gl, gn)
    red = lambda g: {n: float(area_mean(np.where(m, g, np.nan), gl)) for n, m in masks.items()}
    out = cached_series(key, ds, var, dates, int(np.searchsorted(dates, pd.Timestamp(f"{first_year}-01-01"))),
                        [f"{a0}:{a1}", f"{b0}:{b1}"], red, chunk=60, refresh=REFRESH_MONTHS)
    return out, list(masks)


rain_daily_rate, REGION_NAMES = regional(PR, "precip", 1950, "precl_regions")   # mm/day monthly means
reg_m = {n: rain_daily_rate[n] * rain_daily_rate.index.days_in_month for n in REGION_NAMES}   # mm/month

# recent months: % of 1991-2020 calendar-month mean
recent = []
for name, s in reg_m.items():
    base = s[(s.index.year >= CLIM[0]) & (s.index.year <= CLIM[1])]
    clim = base.groupby(base.index.month).mean()
    for d in s.index[-18:]:
        recent.append({"date": d.strftime("%Y-%m-15"), "region": name, "rain_mm": rnd(s[d], 1),
                       "anom_pct": rnd(100 * (s[d] / clim[d.month] - 1), 0)})
write("rain_recent", recent, f"{THREDDS}{PR} (last 18 months; % departure from 1991-2020 monthly mean)")

# ---------------------------------------------------------------------------
# 8a. Convergence zones from GPCP v2.3 monthly precipitation (2.5 deg, 1979-present)
#     SPCZ latitude: latitude of maximum rainfall at each longitude, 155E-140W, 0-30S, averaged over
#     longitude (the line-fit method reviewed by Brown et al. 2020, doi:10.1038/s43017-020-0078-2).
#     Australian-sector ITCZ / monsoon trough: the same method over 110-150E, 25S-15N (an index made here).
# ---------------------------------------------------------------------------
GP = "gpcp/precip.mon.mean.nc"
gplat, gplon, gptime = dap_coord(GP, "lat"), dap_coord(GP, "lon"), dap_coord(GP, "time")
gpdates = pd.DatetimeIndex(days_since_1800(gptime))
c0, c1 = idx_range(gplat, -31, 16)
d0, d1 = idx_range(gplon, 108, 222)
gl, gn = gplat[c0:c1 + 1], gplon[d0:d1 + 1]


def zone_lat(g, latlo, lathi, lonlo, lonhi):
    """Latitude of maximum rainfall at each longitude, averaged over the longitudes."""
    yi = (gl >= latlo) & (gl <= lathi)
    xi = (gn >= lonlo) & (gn <= lonhi)
    m, lats = g[yi][:, xi], gl[yi]
    ok = ~np.all(np.isnan(m), axis=0)
    return float(np.mean(lats[np.argmax(np.where(np.isnan(m), -1, m), axis=0)][ok])) if ok.any() else np.nan


zones = cached_series("gpcp_zones", GP, "precip", gpdates, 0, [f"{c0}:{c1}", f"{d0}:{d1}"],
                      lambda g: {"spcz": zone_lat(g, -30, 0, 155, 220), "itcz": zone_lat(g, -25, 15, 110, 150)},
                      chunk=120, refresh=REFRESH_MONTHS)
spcz, itcz = zones["spcz"], zones["itcz"]
spcz_a, itcz_a = monthly_anom(spcz), monthly_anom(itcz)
for yr in (1983, 1998, 2016):   # sanity check: the SPCZ should sit well north of normal in extreme El Niño summers
    print(f"SPCZ latitude anomaly Jan {yr}: {spcz_a[pd.Timestamp(f'{yr}-01-01')]:+.1f} deg")
conv_rows = [{"date": d.strftime("%Y-%m-15"), "spcz_lat": rnd(spcz[d], 1), "spcz_anom": rnd(spcz_a[d], 1),
              "itcz_lat": rnd(itcz[d], 1), "itcz_anom": rnd(itcz_a[d], 1)} for d in zones.index]
write("convergence_zones", conv_rows, f"{THREDDS}{GP} (latitude in degrees, negative = south; anomaly vs 1991-2020 "
      "monthly mean, positive = north of normal)")

# ---------------------------------------------------------------------------
# 8b. Australian temperature: GHCN-CAMS 0.5 deg monthly 2 m air temperature over land (Fan & van den Dool 2008)
# ---------------------------------------------------------------------------
GT = "ghcncams/air.mon.mean.nc"
tair, _ = regional(GT, "air", 1991, "ghcncams_regions")
temp_recent = []
for name in REGION_NAMES:
    s_t = monthly_anom(tair[name])
    for d in s_t.index[-18:]:
        temp_recent.append({"date": d.strftime("%Y-%m-15"), "region": name, "anom_c": rnd(s_t[d], 1)})
write("temp_recent", temp_recent, f"{THREDDS}{GT} (land 2 m air temperature; anomaly from 1991-2020 monthly mean, deg C)")

# seasonal totals; DJF labelled by the year of its January
SEAS4 = {"DJF": [12, 1, 2], "MAM": [3, 4, 5], "JJA": [6, 7, 8], "SON": [9, 10, 11]}


# ---------------------------------------------------------------------------
# 8c. Bureau of Meteorology AGCD rainfall (v1.0.3, 0.05 degree, on NCI), 1950-2024, for the history tables
# ---------------------------------------------------------------------------
# AGCD is the Bureau's official gridded analysis. NCI's public copy is a fixed release that ends in
# 2024, so the live maps and recent months stay on NOAA PREC/L; the history composites use AGCD.
# Licence: CC BY-NC 4.0, Australian Bureau of Meteorology. Sampled every 10th point (0.5 degrees);
# ocean cells (stored as 0 mm) are masked with the OISST land mask used for the maps.
AGCD = "https://thredds.nci.org.au/thredds/dodsC/zv2/agcd/v1-0-3/precip/total/r005/01month/agcd_v1_precip_total_r005_monthly_{y}.nc"
AGCD_LAST = 2024
agcd_path = os.path.join(CACHE, "agcd_regions.csv")
agcd = pd.read_csv(agcd_path, index_col=0, parse_dates=True, float_precision="round_trip") if os.path.exists(agcd_path) else None
need = [y for y in range(1950, AGCD_LAST + 1) if agcd is None or not ((agcd.index.year == y).sum() == 12)]
if need:
    u0 = AGCD.format(y=need[0])
    alat, alon = dap_coord(u0, "lat")[::10], dap_coord(u0, "lon")[::10]
    lm = np.load(os.path.join(CACHE, "landmask_oisst_0p25.npz")) if os.path.exists(os.path.join(CACHE, "landmask_oisst_0p25.npz")) else None
    if lm is None:
        raise RuntimeError("run pipeline/maps.py once first: it writes the land mask AGCD needs")
    yi = np.clip(np.searchsorted(lm["lat"], alat), 1, len(lm["lat"]) - 1)
    xi = np.clip(np.searchsorted(lm["lon"], alon), 1, len(lm["lon"]) - 1)
    L = lm["land"]
    is_land = (L[yi - 1][:, xi - 1].astype(int) + L[yi][:, xi].astype(int) + L[yi - 1][:, xi].astype(int) + L[yi][:, xi - 1].astype(int)) >= 2
    masks = region_masks(alat, alon)
    rows = {}
    for y in need:
        g = dap_grid(AGCD.format(y=y), "precip", ["0:11", "0:10:690", "0:10:885"])
        for k in range(12):
            f = np.where(is_land, g[k], np.nan)
            rows[pd.Timestamp(f"{y}-{k + 1:02d}-01")] = {n: float(area_mean(np.where(m, f, np.nan), alat)) for n, m in masks.items()}
    new = pd.DataFrame.from_dict(rows, orient="index")
    agcd = pd.concat([agcd, new]) if agcd is not None else new
    agcd = agcd[~agcd.index.duplicated(keep="last")].sort_index()
    agcd.to_csv(agcd_path)
print(f"  agcd_regions: {len(need)} year(s) downloaded, {len(agcd)} months in cache")

# How closely NOAA PREC/L (used for the live maps and recent months) follows AGCD, 1991-2020
agcd_check = []
for n in REGION_NAMES:
    a = agcd[n][(agcd.index.year >= 1991) & (agcd.index.year <= 2020)]
    b = reg_m[n].reindex(a.index)
    ok = a.notna() & b.notna()
    agcd_check.append({"region": n, "r_monthly": rnd(np.corrcoef(a[ok], b[ok])[0, 1], 3),
                       "mean_ratio_noaa_to_agcd": rnd(b[ok].mean() / a[ok].mean(), 3)})
    print(f"  PREC/L vs AGCD, {n}: r = {agcd_check[-1]['r_monthly']}, mean ratio {agcd_check[-1]['mean_ratio_noaa_to_agcd']}")
write("agcd_check", agcd_check, f"{AGCD} (Bureau of Meteorology AGCD v1.0.3, CC BY-NC 4.0) vs {THREDDS}{PR}; monthly regional totals 1991-2020")


def seasonal(series, how="sum"):
    df = series.to_frame("v")
    df["yr"] = df.index.year + (df.index.month == 12)
    df["sea"] = [next(k for k, v in SEAS4.items() if m in v) for m in df.index.month]
    g = df.groupby(["sea", "yr"])["v"]
    out = g.sum() if how == "sum" else g.mean()
    return out[g.count() == 3]                          # complete seasons only


rain_sea = {n: seasonal(agcd[n]) for n in REGION_NAMES}           # history: Bureau AGCD, 1950-2024
oni_sea = roni_df[roni_df.season.isin(SEAS4)].set_index(["season", "year"])["roni"]   # ENSO state from RONI
dmi_sea = seasonal(dmi, "mean")
sam_sea = seasonal(sam_s, "mean")


def cls(v, thr, pos_lab, neg_lab):
    if v is None or np.isnan(v):
        return None
    return pos_lab if v >= thr else neg_lab if v <= -thr else "Neutral"


T_ENSO, T_IOD, T_SAM = 0.8, 0.4, 0.5
states = {}
for (sea, yr) in rain_sea["Australia"].index:
    e = oni_sea.get((sea, yr), np.nan)
    i = dmi_sea.get((sea, yr), np.nan)
    s = sam_sea.get((sea, yr), np.nan)
    states[(sea, yr)] = {"ENSO": cls(e, T_ENSO, "El Niño", "La Niña"), "IOD": cls(i, T_IOD, "Positive IOD", "Negative IOD"),
                         "SAM": cls(s, T_SAM, "Positive SAM", "Negative SAM")}

comp = []
CLASSES = {"ENSO": ["El Niño", "Neutral", "La Niña"], "IOD": ["Positive IOD", "Neutral", "Negative IOD"],
           "SAM": ["Positive SAM", "Neutral", "Negative SAM"]}
for name, rs in rain_sea.items():
    for sea in SEAS4:
        r = rs.xs(sea, level=0)
        base = r[(r.index >= CLIM[0]) & (r.index <= CLIM[1])]
        mean, med = base.mean(), base.median()
        for pair in [("ENSO", "IOD"), ("ENSO", "SAM")]:
            if pair[1] == "IOD" and sea not in ("JJA", "SON"):
                continue                                    # the IOD is weak or absent outside winter-spring
            for a in CLASSES[pair[0]] + ["Any"]:
                for b in CLASSES[pair[1]] + ["Any"]:
                    yrs = [y for y in r.index if states[(sea, y)][pair[0]] is not None
                           and states[(sea, y)][pair[1]] is not None
                           and (a == "Any" or states[(sea, y)][pair[0]] == a)
                           and (b == "Any" or states[(sea, y)][pair[1]] == b)]
                    v = r[yrs]
                    comp.append({"key": f"{name}|{sea}|{pair[1]}|{a}|{b}", "region": name, "season": sea,
                                 "pairing": f"ENSO × {pair[1]}", "enso": a, "other": b, "n": len(yrs),
                                 "anom_pct": rnd(100 * (v.mean() / mean - 1), 0) if len(yrs) else None,
                                 "above_median_pct": rnd(100 * (v > med).mean(), 0) if len(yrs) else None,
                                 "years": ", ".join(str(y) for y in yrs)})
first_yr = {"IOD": int(min(y for (s, y) in states)), "SAM": 1979}
write("rain_composites", comp,
      f"Bureau of Meteorology AGCD v1.0.3 ({AGCD}, CC BY-NC 4.0), seasonal totals 1950-{AGCD_LAST}, classified by {U_RONI} (ENSO, ±{T_ENSO}), ERSSTv6 DMI (±{T_IOD} °C) "
      f"and {U_AAO} (SAM, ±{T_SAM}); rainfall % departure from the 1991-2020 seasonal mean; "
      f"'above median' = share of the years whose total beat the 1991-2020 median")

# ---------------------------------------------------------------------------
# 9. Status: one row per driver, latest value and state
# ---------------------------------------------------------------------------
def last(rows, key):
    r = [x for x in rows if x.get(key) is not None]
    return r[-1], r


status = []


def add(driver, index, row, val, units, state, prev, prev_label, source, note=""):
    status.append({"driver": driver, "index": index, "as_of": row, "value": rnd(val), "units": units, "state": state,
                   "change": rnd(val - prev) if prev is not None else None, "change_period": prev_label,
                   "source": source, "note": note})


rw = rel_w.dropna()
add("ENSO", "Relative Niño 3.4, weekly", rw.index[-1].date().isoformat(), rw.iloc[-1], "°C",
    cls(rw.iloc[-1], T_ENSO, "El Niño", "La Niña") + (" levels" if abs(rw.iloc[-1]) >= T_ENSO else ""),
    rw.iloc[-5] if len(rw) > 4 else None, "4 weeks", "NOAA OISST v2.1 (computed here)",
    f"BoM's operational index since Sep 2025; El Niño ≥ +{T_ENSO} °C, La Niña ≤ −{T_ENSO} °C (sustained)")
r_ = roni[-1]
add("ENSO", f"RONI ({r_['season']} {r_['year']})", r_["date"], r_["roni"], "°C",
    cls(r_["roni"], 0.5, "El Niño", "La Niña") + " (NOAA)", roni[-4]["roni"], "3 seasons earlier", "NOAA CPC",
    "NOAA's official ENSO index since Feb 2026; threshold ±0.5 °C")
w = week.iloc[-1]
add("ENSO", "Traditional Niño 3.4, weekly", w["date"], w["nino34"], "°C", "Includes background warming",
    week.iloc[-5]["nino34"], "4 weeks", "NOAA CPC (OISST v2.1)",
    "Not relative to the warming tropics, so it overstates El Niño; shown for comparison")
s_, _ = last(soi, "soi")
add("ENSO", "SOI (standardised)", s_["date"], s_["soi"], "std", cls(s_["soi"], 1.0, "La Niña-like", "El Niño-like"),
    soi[-4]["soi"], "3 months", "NOAA CPC", "Negative = El Niño-like. BoM's Troup SOI uses another scale (±7)")

d_ = dmi_w.dropna()
above = 0
for v in reversed(d_.values):            # consecutive latest weeks beyond a threshold of the same sign
    if (d_.iloc[-1] >= T_IOD and v >= T_IOD) or (d_.iloc[-1] <= -T_IOD and v <= -T_IOD):
        above += 1
    else:
        break
iod_state = ("Above positive threshold" if d_.iloc[-1] >= T_IOD else "Below negative threshold" if d_.iloc[-1] <= -T_IOD
             else "Neutral range")
add("IOD", "DMI weekly", d_.index[-1].date().isoformat(), d_.iloc[-1], "°C", iod_state,
    d_.iloc[-5] if len(d_) > 4 else None, "4 weeks", "NOAA OISST v2.1 (computed here)",
    (f"{above} consecutive week{'s' if above != 1 else ''} beyond ±{T_IOD} °C. " if above else "")
    + "BoM declares an event only when the index stays beyond the threshold")
dm_, _ = last(dmi_rows, "dmi")
add("IOD", "DMI monthly", dm_["date"], dm_["dmi"], "°C", cls(dm_["dmi"], T_IOD, "Positive IOD", "Negative IOD"),
    dmi_rows[-4]["dmi"], "3 months", "NOAA PSL ERSSTv6 (computed here)")
sm_ = sam[-1]
add("SAM", "SAM / AAO, monthly mean", sm_["date"], sm_["sam"], "std", cls(sm_["sam"], 1.0, "Positive SAM", "Negative SAM"),
    sam[-4]["sam"], "3 months", "NOAA CPC",
    "A monthly mean. SAM swings over 1–3 weeks, so the daily index (BoM) can already differ")
mj = mjo[-1]
add("MJO", f"MJO phase {mj['phase']}", mj["date"], mj["amp"], "amplitude",
    f"Phase {mj['phase']}" + (" (active)" if mj["amp"] >= 1 else " (weak)"), mjo[-8]["amp"], "7 days",
    "NOAA PSL real-time OMI", "Amplitude ≥ 1 = active MJO")
for k, lab in [("coral", "Coral Sea SST"), ("tasman", "Tasman Sea SST"), ("nwaus", "NW Australian seas SST"),
               ("seind", "SE Indian Ocean SST"), ("tropics", "Tropical mean SST (20°S–20°N)")]:
    r2, _ = last(seas_rows, k)
    add("Seas", lab, r2["date"], r2[k], "°C anomaly", "Near normal" if abs(r2[k]) < 0.25 else "Warmer than normal" if r2[k] > 0 else "Cooler than normal",
        seas_rows[-4][k], "3 months", "NOAA PSL ERSSTv6 (computed here)")
tp_, tpv = last(tpi_rows, "tpi")
tl_, _ = last(tpi_rows, "tpi_13yr")
add("IPO", "IPO tripole index (12-month mean)", tp_["date"], float(np.nanmean([r["tpi"] for r in tpv[-12:]])), "°C",
    "Positive (warm) phase" if tl_["tpi_13yr"] > 0 else "Negative (cool) phase", None, "", "NOAA PSL ERSSTv6 (computed here)",
    f"13-year mean {tl_['tpi_13yr']:+.2f} °C to {tl_['date'][:4]}. ENSO's effect on Australia has been weaker in warm IPO phases")
cz = [r for r in conv_rows if r["spcz_lat"] is not None]
add("SPCZ", "SPCZ latitude (155°E–140°W)", cz[-1]["date"], cz[-1]["spcz_anom"], "° lat anomaly",
    "North of normal" if cz[-1]["spcz_anom"] > 0 else "South of normal", cz[-4]["spcz_anom"], "3 months", "NOAA PSL GPCP v2.3 (computed here)",
    f"Mean latitude {cz[-1]['spcz_lat']:.1f}°. El Niño shifts it north-east; extreme events can make it zonal")
add("ITCZ", "ITCZ / monsoon trough latitude (110–150°E)", cz[-1]["date"], cz[-1]["itcz_anom"], "° lat anomaly",
    "North of normal" if cz[-1]["itcz_anom"] > 0 else "South of normal", cz[-4]["itcz_anom"], "3 months", "NOAA PSL GPCP v2.3 (computed here)",
    f"Mean latitude {cz[-1]['itcz_lat']:.1f}°. In the wet season this is the monsoon trough over northern Australia")
write("status", status, "Latest rows of the other datasets in this pipeline")

# ENSO event peaks by RONI: each season belongs to the event year starting in June
pk = {}
for r in roni:
    ey = r["year"] if SEAS.index(r["season"]) >= 5 else r["year"] - 1
    if r["roni"] > pk.get(ey, (-99, ""))[0]:
        pk[ey] = (r["roni"], f"{r['season']} {r['year']}")
peaks = sorted(({"event": f"{ey}–{str(ey + 1)[2:]}", "peak_roni": v, "peak_season": sname} for ey, (v, sname) in pk.items()
                if v >= 1.5), key=lambda x: -x["peak_roni"])
for i, p in enumerate(peaks, 1):
    p["rank"] = i
cur_ey = roni[-1]["year"] if SEAS.index(roni[-1]["season"]) >= 5 else roni[-1]["year"] - 1
for p in peaks:
    p["current"] = p["event"].startswith(str(cur_ey))
write("enso_peaks", peaks, U_RONI + " (strongest El Niño events by peak RONI since 1950; the current event may still be rising)")

# Current-state composites: the classes now, for the season ahead
cur = {"ENSO": cls(r_["roni"], T_ENSO, "El Niño", "La Niña"), "IOD": cls(dm_["dmi"], T_IOD, "Positive IOD", "Negative IOD"),
       "SAM": cls(float(sam_s.iloc[-3:].mean()), T_SAM, "Positive SAM", "Negative SAM")}
write("current_classes", [{"driver": k, "class": v} for k, v in cur.items()],
      "RONI latest season (±0.8), ERSSTv6 DMI latest month (±0.4), mean of the last 3 months of CPC AAO (±0.5)")

print(json.dumps(written))
