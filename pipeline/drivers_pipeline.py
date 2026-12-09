"""
Australian climate drivers dashboard - data pipeline
=====================================================
Downloads public climate-driver indices and gridded data from NOAA (CPC and PSL),
computes indices and rainfall composites, and writes one JSON file per dataset
({rows, meta}) into the output folder given as the first argument.

Needs only Python's standard library plus numpy and pandas.
Every download is a plain read-only HTTPS GET.

Sources
  NOAA CPC : weekly OISST Nino indices, monthly Nino indices, ONI, SOI, AAO (SAM)
  NOAA PSL : ERSSTv5 (monthly IOD/DMI and seas around Australia),
             OISST v2.1 daily (weekly IOD), real-time OMI (ROMI, for the MJO),
             NCEP/NCAR Reanalysis 1 (subtropical ridge, blocking index),
             PREC/L 0.5 deg land precipitation (Australian rainfall)
"""
import sys, os, re, json, math, datetime as dt, urllib.request
import numpy as np
import pandas as pd

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
os.makedirs(OUT, exist_ok=True)
NOW = dt.datetime.now(dt.timezone.utc)
CLIM = (1991, 2020)                      # base period for every anomaly computed here
THREDDS = "https://psl.noaa.gov/thredds/dodsC/Datasets/"
CODE = open(__file__).read()             # stored with every output, so each number's code travels with it


# ---------------------------------------------------------------------------
# Download helpers
# ---------------------------------------------------------------------------
def get(url, timeout=180, tries=4):
    """Read-only HTTPS GET; retries a few times because the THREDDS server sometimes answers 502/504."""
    import time
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return r.read().decode("latin-1")
        except Exception as e:
            if k == tries - 1:
                raise RuntimeError(f"Download failed after {tries} tries: {url}: {e}")
            time.sleep(15 * (k + 1))


def dap_coord(ds, name):
    """Read a 1-D coordinate (lat, lon, time, level) of an OPeNDAP dataset as numpy."""
    txt = get(f"{THREDDS}{ds}.ascii?{name}")
    body = txt.split("---------------------------------------------", 1)[1]
    nums = body.split("\n", 2)[2]
    return np.array([float(v) for v in re.split(r"[,\s]+", nums.strip()) if v])


def dap_grid(ds, var, slices):
    """Read var[slices] (a list of 'a:b' or 'a:s:b' index strings) through OPeNDAP ASCII."""
    q = "".join(f"[{s}]" for s in slices)
    txt = get(f"{THREDDS}{ds}.ascii?{var}{q}", timeout=600)
    body = txt.split("---------------------------------------------", 1)[1]
    head = re.search(rf"{var}\.{var}((?:\[\d+\])+)", body)
    shape = [int(x) for x in re.findall(r"\[(\d+)\]", head.group(1))]
    vals = []
    for line in body[head.end():].splitlines():
        if line.startswith("["):
            vals.extend(float(v) for v in line.split("]", )[-1].lstrip(",").split(","))
        elif vals and not line.strip():
            break
    a = np.array(vals).reshape(shape)
    a[(a < -1e5) | (a > 1e5)] = np.nan               # fill values
    return a


def idx_range(coord, lo, hi):
    """Index range (first:last) of coord values within [lo, hi], whatever the coord's order."""
    ii = np.where((coord >= lo) & (coord <= hi))[0]
    return int(ii.min()), int(ii.max())


def area_mean(field, lat):
    """cos(latitude)-weighted mean over the last two axes (lat, lon), ignoring NaN."""
    w = np.cos(np.deg2rad(lat))[:, None] * np.ones(field.shape[-1])[None, :]
    w = np.broadcast_to(w, field.shape)
    ok = ~np.isnan(field)
    return np.nansum(field * w, axis=(-2, -1)) / np.sum(np.where(ok, w, 0), axis=(-2, -1))


def days_since_1800(t):
    return [dt.datetime(1800, 1, 1) + dt.timedelta(days=float(x)) for x in t]


def hours_since_1800(t):
    return [dt.datetime(1800, 1, 1) + dt.timedelta(hours=float(x)) for x in t]


def monthly_anom(s):
    """Anomaly of a monthly series (DatetimeIndex) from its 1991-2020 calendar-month means."""
    base = s[(s.index.year >= CLIM[0]) & (s.index.year <= CLIM[1])]
    clim = base.groupby(base.index.month).mean()
    return s - clim.reindex(s.index.month).values


def rnd(x, n=2):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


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
write("oni", oni, U_ONI)
oni_df = pd.DataFrame(oni)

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
# 3. SST indices from ERSSTv5 (monthly): IOD (DMI) and seas around Australia
# ---------------------------------------------------------------------------
E = "noaa.ersst.v5/sst.mnmean.nc"
elat, elon, etime = dap_coord(E, "lat"), dap_coord(E, "lon"), dap_coord(E, "time")
edates = pd.DatetimeIndex(days_since_1800(etime))
t0 = int(np.searchsorted(edates, pd.Timestamp("1950-01-01")))
la0, la1 = idx_range(elat, -46, 12)
lo0, lo1 = idx_range(elon, 48, 168)
sst = dap_grid(E, "sst", [f"{t0}:{len(etime)-1}", f"{la0}:{la1}", f"{lo0}:{lo1}"])
slat, slon, sdates = elat[la0:la1 + 1], elon[lo0:lo1 + 1], edates[t0:]


def box(latlo, lathi, lonlo, lonhi):
    yi = (slat >= latlo) & (slat <= lathi)
    xi = (slon >= lonlo) & (slon <= lonhi)
    s = pd.Series(area_mean(sst[:, yi][:, :, xi], slat[yi]), index=sdates)
    return monthly_anom(s)


dmi = box(-10, 10, 50, 70) - box(-10, 0, 90, 110)          # Saji et al. (1999) boxes
seas = {"coral": box(-25, -10, 147, 160), "tasman": box(-45, -30, 150, 165), "nwaus": box(-20, -10, 110, 130),
        "seind": box(-35, -20, 100, 115)}
dmi_rows = [{"date": d.strftime("%Y-%m-15"), "dmi": rnd(v)} for d, v in dmi.items() if not np.isnan(v)]
write("dmi_monthly", dmi_rows, f"{THREDDS}{E} (ERSSTv5; DMI = 50-70E,10S-10N minus 90-110E,10S-0; anomalies vs 1991-2020)")
seas_rows = [{"date": d.strftime("%Y-%m-15"), **{k: rnd(seas[k][d]) for k in seas}} for d in sdates if d.year >= 1979]
write("seas_monthly", seas_rows, f"{THREDDS}{E} (ERSSTv5 area means, anomalies vs 1991-2020)")

# ---------------------------------------------------------------------------
# 4. Weekly IOD from OISST v2.1 daily (0.25 deg, sampled every 1 deg), 1991-2020 daily climatology
# ---------------------------------------------------------------------------
O = f"noaa.oisst.v2.highres/sst.day.mean.{NOW.year}.nc"
OL = "noaa.oisst.v2.highres/sst.day.mean.ltm.1991-2020.nc"
try:
    olat, olon, otime = dap_coord(O, "lat"), dap_coord(O, "lon"), dap_coord(O, "time")
except Exception:                                           # early January: use last year's file
    O = f"noaa.oisst.v2.highres/sst.day.mean.{NOW.year-1}.nc"
    olat, olon, otime = dap_coord(O, "lat"), dap_coord(O, "lon"), dap_coord(O, "time")
odates = pd.DatetimeIndex(days_since_1800(otime))


def obox(latlo, lathi, lonlo, lonhi, ds, nt):
    a0, a1 = idx_range(olat, latlo, lathi)
    b0, b1 = idx_range(olon, lonlo, lonhi)
    parts = []
    for s in range(0, nt, 30):      # 30-day requests: one long request times out at the server
        e = min(s + 29, nt - 1)
        parts.append(dap_grid(ds, "sst", [f"{s}:{e}", f"{a0}:4:{a1}", f"{b0}:4:{b1}"]))
    return area_mean(np.concatenate(parts), olat[a0:a1 + 1:4])


west = obox(-10, 10, 50, 70, O, len(otime)) - obox(-10, 10, 50, 70, OL, 365)[np.minimum(odates.dayofyear - 1, 364)]
east = obox(-10, 0, 90, 110, O, len(otime)) - obox(-10, 0, 90, 110, OL, 365)[np.minimum(odates.dayofyear - 1, 364)]
dmi_d = pd.Series(west - east, index=odates)
wk = dmi_d.resample("W-SUN", label="right", closed="right")      # weeks ending Sunday
dmi_w = wk.mean()[wk.count() == 7]                                # full weeks only
write("dmi_weekly", [{"date": d.date().isoformat(), "dmi": rnd(v)} for d, v in dmi_w.items()],
      f"{THREDDS}{O} minus {THREDDS}{OL}; weekly means of daily DMI, weeks ending Sunday")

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
# 7. Southern Hemisphere circulation from NCEP/NCAR Reanalysis 1 (monthly means)
#    STR: zonal-mean MSLP over 145-150E, interior max between 20S and 50S (after Drosdowsky 2005)
#    Blocking index at 140E (Pook & Gibson 1999 form used by BoM):
#      BI = 0.5*(U25 + U30 - U40 - 2*U45 - U50 + U55 + U60), 500 hPa zonal wind
# ---------------------------------------------------------------------------
R_SLP = "ncep.reanalysis.derived/surface/slp.mon.mean.nc"
R_U = "ncep.reanalysis.derived/pressure/uwnd.mon.mean.nc"
rlat, rlon, rtime = dap_coord(R_SLP, "lat"), dap_coord(R_SLP, "lon"), dap_coord(R_SLP, "time")
rdates = pd.DatetimeIndex(hours_since_1800(rtime)) if rtime.max() > 1e6 else pd.DatetimeIndex(days_since_1800(rtime))
r0 = int(np.searchsorted(rdates, pd.Timestamp("1979-01-01")))
a0, a1 = idx_range(rlat, -50, -20)     # search 20-50S; a month whose maximum sits on either edge gets no value
b0, b1 = idx_range(rlon, 145, 150)
slp = dap_grid(R_SLP, "slp", [f"{r0}:{len(rtime)-1}", f"{a0}:{a1}", f"{b0}:{b1}"]).mean(axis=2)
plat = rlat[a0:a1 + 1]
inten, pos = [], []
for prof in slp:
    k = int(np.nanargmax(prof))
    if 0 < k < len(prof) - 1:                                       # parabola through the 3 points round the max
        y0, y1, y2 = prof[k - 1], prof[k], prof[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if den != 0 else 0.0
        inten.append(y1 - 0.25 * (y0 - y2) * off)
        pos.append(plat[k] + off * (plat[k + 1] - plat[k]))
    else:                                                           # no interior maximum: ridge not defined
        inten.append(np.nan); pos.append(np.nan)
sd = rdates[r0:]
str_i, str_p = pd.Series(inten, index=sd), pd.Series(pos, index=sd)
str_rows = [{"date": d.strftime("%Y-%m-15"), "intensity": rnd(str_i[d]), "intensity_anom": rnd(monthly_anom(str_i)[d]),
             "position": rnd(str_p[d]), "position_anom": rnd(monthly_anom(str_p)[d])} for d in sd]
write("str_monthly", str_rows, f"{THREDDS}{R_SLP} (hPa; position in degrees latitude, negative = south)")

ulev = dap_coord(R_U, "level")
L = int(np.where(ulev == 500)[0][0])
ulat, ulon = dap_coord(R_U, "lat"), dap_coord(R_U, "lon")
utime = dap_coord(R_U, "time")
udates = pd.DatetimeIndex(hours_since_1800(utime)) if utime.max() > 1e6 else pd.DatetimeIndex(days_since_1800(utime))
u0 = int(np.searchsorted(udates, pd.Timestamp("1979-01-01")))
c0, c1 = idx_range(ulat, -60, -25)
X = int(np.where(ulon == 140)[0][0])
u = dap_grid(R_U, "uwnd", [f"{u0}:{len(utime)-1}", f"{L}:{L}", f"{c0}:{c1}", f"{X}:{X}"])[:, 0, :, 0]
ul = ulat[c0:c1 + 1]
U = lambda la: u[:, int(np.where(ul == -la)[0][0])]
bi = 0.5 * (U(25) + U(30) - U(40) - 2 * U(45) - U(50) + U(55) + U(60))
bi_s = pd.Series(bi, index=udates[u0:])
bi_rows = [{"date": d.strftime("%Y-%m-15"), "bi": rnd(v), "bi_anom": rnd(monthly_anom(bi_s)[d])} for d, v in bi_s.items()]
write("blocking_monthly", bi_rows, f"{THREDDS}{R_U} (500 hPa u at 140E; m/s)")

# ---------------------------------------------------------------------------
# 8. Australian rainfall: PREC/L 0.5 deg land precipitation (mm/day monthly means)
# ---------------------------------------------------------------------------
PR = "precl/0.5deg/precip.mon.mean.0.5x0.5.nc"
plat_, plon_, ptime = dap_coord(PR, "lat"), dap_coord(PR, "lon"), dap_coord(PR, "time")
pdates = pd.DatetimeIndex(hours_since_1800(ptime))
p0 = int(np.searchsorted(pdates, pd.Timestamp("1950-01-01")))
a0, a1 = idx_range(plat_, -44, -10.5)
b0, b1 = idx_range(plon_, 112, 154)
chunks = []
for s in range(p0, len(ptime), 60):                     # 5-year chunks keep each request modest
    e = min(s + 59, len(ptime) - 1)
    chunks.append(dap_grid(PR, "precip", [f"{s}:{e}", f"{a0}:{a1}", f"{b0}:{b1}"]))
pr = np.concatenate(chunks) * pdates[p0:].days_in_month.values[:, None, None]   # mm/month
glat, glon = plat_[a0:a1 + 1], plon_[b0:b1 + 1]
LA, LO = np.meshgrid(glat, glon, indexing="ij")
REGIONS = {   # approximations of Bureau of Meteorology regions, on the 0.5 deg land grid
    "Australia": np.ones_like(LA, bool),
    "Northern Australia": LA > -26,
    "Southern Australia": LA <= -26,
    "Southeastern Australia": (LA < -33.5) & (LO > 135.5),
    "Southwestern Australia": (LA < -30) & (LA < -30 - (LO - 115)),
    "Tasmania": (LA < -39.4) & (LO > 143.5) & (LO < 148.6),
}
pdts = pdates[p0:]
reg_m = {}
for name, mask in REGIONS.items():
    f = np.where(mask[None], pr, np.nan)
    reg_m[name] = pd.Series(area_mean(f, glat), index=pdts)

# recent months: % of 1991-2020 calendar-month mean
recent = []
for name, s in reg_m.items():
    base = s[(s.index.year >= CLIM[0]) & (s.index.year <= CLIM[1])]
    clim = base.groupby(base.index.month).mean()
    for d in s.index[-18:]:
        recent.append({"date": d.strftime("%Y-%m-15"), "region": name, "rain_mm": rnd(s[d], 1),
                       "anom_pct": rnd(100 * (s[d] / clim[d.month] - 1), 0)})
write("rain_recent", recent, f"{THREDDS}{PR} (last 18 months; % departure from 1991-2020 monthly mean)")

# seasonal totals; DJF labelled by the year of its January
SEAS4 = {"DJF": [12, 1, 2], "MAM": [3, 4, 5], "JJA": [6, 7, 8], "SON": [9, 10, 11]}


def seasonal(series, how="sum"):
    df = series.to_frame("v")
    df["yr"] = df.index.year + (df.index.month == 12)
    df["sea"] = [next(k for k, v in SEAS4.items() if m in v) for m in df.index.month]
    g = df.groupby(["sea", "yr"])["v"]
    out = g.sum() if how == "sum" else g.mean()
    return out[g.count() == 3]                          # complete seasons only


rain_sea = {n: seasonal(s) for n, s in reg_m.items()}
oni_sea = oni_df[oni_df.season.isin(SEAS4)].set_index(["season", "year"])["oni"]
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
      f"{THREDDS}{PR} seasonal totals, classified by {U_ONI} (ENSO, ±{T_ENSO}), ERSSTv5 DMI (±{T_IOD} °C) "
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


w = week.iloc[-1]
add("ENSO", "Niño 3.4 weekly SST anomaly", w["date"], w["nino34"], "°C",
    cls(w["nino34"], T_ENSO, "El Niño", "La Niña") + (" levels" if abs(w["nino34"]) >= T_ENSO else ""),
    week.iloc[-5]["nino34"], "4 weeks", "NOAA CPC (OISST v2.1)", f"El Niño level ≥ +{T_ENSO} °C, La Niña ≤ −{T_ENSO} °C (BoM thresholds)")
o = oni[-1]
add("ENSO", f"ONI ({o['season']} {o['year']})", o["date"], o["oni"], "°C",
    cls(o["oni"], 0.5, "El Niño", "La Niña") + " (NOAA)", oni[-4]["oni"], "3 seasons earlier", "NOAA CPC (ERSSTv5)",
    "NOAA El Niño/La Niña threshold ±0.5 °C")
s_, _ = last(soi, "soi")
add("ENSO", "SOI (standardised)", s_["date"], s_["soi"], "std", cls(s_["soi"], 1.0, "La Niña-like", "El Niño-like"),
    soi[-4]["soi"], "3 months", "NOAA CPC", "Negative = El Niño-like; ±1 standard deviation used here (my pick)")
d_ = dmi_w.dropna()
add("IOD", "DMI weekly", d_.index[-1].date().isoformat(), d_.iloc[-1], "°C",
    cls(d_.iloc[-1], T_IOD, "Positive IOD", "Negative IOD") + (" levels" if abs(d_.iloc[-1]) >= T_IOD else ""),
    d_.iloc[-5] if len(d_) > 4 else None, "4 weeks", "NOAA PSL OISST v2.1 (computed here)",
    f"Positive ≥ +{T_IOD} °C, negative ≤ −{T_IOD} °C (BoM thresholds)")
dm_, _ = last(dmi_rows, "dmi")
add("IOD", "DMI monthly", dm_["date"], dm_["dmi"], "°C", cls(dm_["dmi"], T_IOD, "Positive IOD", "Negative IOD"),
    dmi_rows[-4]["dmi"], "3 months", "NOAA PSL ERSSTv5 (computed here)")
sm_ = sam[-1]
add("SAM", "SAM / AAO monthly", sm_["date"], sm_["sam"], "std", cls(sm_["sam"], 1.0, "Positive SAM", "Negative SAM"),
    sam[-4]["sam"], "3 months", "NOAA CPC", "±1 standard deviation (my pick)")
mj = mjo[-1]
add("MJO", f"MJO phase {mj['phase']}", mj["date"], mj["amp"], "amplitude",
    f"Phase {mj['phase']}" + (" (active)" if mj["amp"] >= 1 else " (weak)"), mjo[-8]["amp"], "7 days",
    "NOAA PSL real-time OMI", "Amplitude ≥ 1 = active MJO")
st_, sv = last(str_rows, "intensity_anom")
stale = (NOW.date() - dt.date.fromisoformat(str_rows[-1]["date"])).days > 75
add("STR", "Subtropical ridge intensity (145–150°E)", st_["date"], st_["intensity_anom"], "hPa anomaly",
    "Stronger than normal" if st_["intensity_anom"] > 0 else "Weaker than normal", sv[-4]["intensity_anom"],
    "3 defined months earlier", "NCEP/NCAR Reanalysis 1 via NOAA PSL",
    "Source data stop at this month" if stale else "")
sp_, spv = last(str_rows, "position_anom")
add("STR", "Subtropical ridge position (145–150°E)", sp_["date"], sp_["position_anom"], "° lat anomaly",
    "South of normal" if sp_["position_anom"] < 0 else "North of normal", spv[-4]["position_anom"],
    "3 defined months earlier", "NCEP/NCAR Reanalysis 1 via NOAA PSL", "Source data stop at this month" if stale else "")
b_ = bi_rows[-1]
add("Blocking", "Blocking index at 140°E", b_["date"], b_["bi_anom"], "m/s anomaly",
    "More blocking than normal" if b_["bi_anom"] > 0 else "Less blocking than normal", bi_rows[-4]["bi_anom"], "3 months",
    "NCEP/NCAR Reanalysis 1 via NOAA PSL", "Source data stop at this month" if stale else "")
for k, lab in [("coral", "Coral Sea SST"), ("tasman", "Tasman Sea SST"), ("nwaus", "NW Australian seas SST"),
               ("seind", "SE Indian Ocean SST")]:
    r_, _ = last(seas_rows, k)
    add("Seas", lab, r_["date"], r_[k], "°C anomaly", "Warmer than normal" if r_[k] > 0 else "Cooler than normal",
        seas_rows[-4][k], "3 months", "NOAA PSL ERSSTv5 (computed here)")
write("status", status, "Latest rows of the other datasets in this pipeline")

# Current-state composites: the classes now, for the season ahead
cur = {"ENSO": cls(o["oni"], T_ENSO, "El Niño", "La Niña"), "IOD": cls(dm_["dmi"], T_IOD, "Positive IOD", "Negative IOD"),
       "SAM": cls(float(sam_s.iloc[-3:].mean()), T_SAM, "Positive SAM", "Negative SAM")}
write("current_classes", [{"driver": k, "class": v} for k, v in cur.items()],
      "ONI latest season (±0.8), ERSSTv5 DMI latest month (±0.4), mean of the last 3 months of CPC AAO (±0.5)")

print(json.dumps(written))
