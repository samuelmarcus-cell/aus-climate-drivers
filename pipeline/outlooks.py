"""
Forecasts and stratosphere products published by NOAA CPC, for the climate drivers page.

    python pipeline/outlooks.py dashboard_data

Writes dashboard_data/outlooks.json and copies images to dashboard_data/external/:

  ENSO outlook   CPC's official probabilities of La Niña / neutral / El Niño for the next nine
                 overlapping seasons, and of each strength category, both on the relative index
                 (RONI) CPC has used since February 2026. Read from the tables on CPC's pages.
  ECMWF plume    ECMWF SEAS5 relative Niño 3.4 plume from ECMWF's open-charts API (CC BY 4.0).
  NMME plume     CPC's North American Multi-Model Ensemble Niño 3.4 forecast (an image; CPC
                 publishes no data file). These are traditional Niño 3.4 anomalies.
  Stratosphere   CPC's Southern Hemisphere polar vortex area (450 K), polar stratospheric cloud
                 area, eddy heat flux at 100 hPa and ozone hole area (images, updated daily in season).

Every item records the page or file it came from and when it was fetched. If a product is
missing (for example the ozone-hole chart outside August-December), it is left out and the
page says so, rather than the run failing.
"""
import sys, os, re, json, html, datetime as dt, urllib.request

OUT = sys.argv[1] if len(sys.argv) > 1 else "dashboard_data"
CACHE = sys.argv[2] if len(sys.argv) > 2 else "cache"
os.makedirs(os.path.join(OUT, "external"), exist_ok=True)
CPC = "https://www.cpc.ncep.noaa.gov"
NOW = dt.datetime.now(dt.timezone.utc)
out = {"fetched": NOW.strftime("%Y-%m-%d %H:%M UTC")}


# GitHub's runners have no IPv6 route, but some servers (NASA Ozone Watch) offer an IPv6 address first,
# which fails with "Network is unreachable". Ask for IPv4 addresses when a server has them.
import socket
_getaddrinfo = socket.getaddrinfo


def _ipv4_first(host, *a, **k):
    res = _getaddrinfo(host, *a, **k)
    v4 = [r for r in res if r[0] == socket.AF_INET]
    return v4 or res


socket.getaddrinfo = _ipv4_first


def fetch(url, binary=False, tries=3):
    """Download a URL, trying up to three times (waiting 10 s, then 30 s) before giving up."""
    import time
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                b = r.read()
            return b if binary else b.decode("utf-8", "replace")
        except Exception:
            if k == tries - 1:
                raise
            time.sleep((10, 30)[min(k, 1)])


def tables(page):
    """Every HTML table on a page as a list of rows of cell text."""
    found = []
    for t in re.findall(r"<table.*?</table>", page, flags=re.S):
        rows = []
        for r in re.findall(r"<tr.*?</tr>", t, flags=re.S):
            cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                     for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, flags=re.S)]
            rows.append(cells)
        found.append(rows)
    return found


def issued(page):
    m = re.search(r"Issued\s+([A-Z][a-z]+ \d{4})", re.sub(r"<[^>]+>", " ", page))
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# ENSO outlook probabilities (CPC, relative index)
# ---------------------------------------------------------------------------
try:
    url = f"{CPC}/products/analysis_monitoring/enso/roni/probabilities/"
    page = fetch(url)
    t = next(t for t in tables(page) if t and t[0][:4] == ["Season", "La Niña", "Neutral", "El Niño"])
    out["enso_probs"] = {"issued": issued(page), "url": url,
                         "rows": [{"season": r[0].split()[0], "la_nina": int(r[1]), "neutral": int(r[2]), "el_nino": int(r[3])}
                                  for r in t[1:] if len(r) == 4]}
    url = f"{CPC}/products/analysis_monitoring/enso/roni/strengths/"
    page = fetch(url)
    t = next(t for t in tables(page) if t and t[0] and t[0][0] == "Season" and len(t[0]) == 10)
    cats = ["≤ −2.0", "−2.0 to −1.5", "−1.5 to −1.0", "−1.0 to −0.5", "−0.5 to +0.5", "+0.5 to +1.0",
            "+1.0 to +1.5", "+1.5 to +2.0", "≥ +2.0"]
    out["enso_strengths"] = {"issued": issued(page), "url": url, "categories": cats,
                             "rows": [{"season": r[0].split()[0], "p": [int(x) for x in r[1:]]} for r in t[1:] if len(r) == 10]}
    print("ENSO probabilities issued", out["enso_probs"]["issued"], "-", len(out["enso_probs"]["rows"]), "seasons")
except Exception as e:
    print("ENSO probabilities skipped:", e)


# ---------------------------------------------------------------------------
# Images: NMME plume and the stratosphere charts
# ---------------------------------------------------------------------------
def image(key, path_options, page_url, what):
    for p in path_options:
        url = CPC + p
        try:
            b = fetch(url, binary=True)
            if not b.startswith(b"\x89PNG") and not b.startswith(b"GIF8"):
                continue
            fn = key + (".png" if b.startswith(b"\x89PNG") else ".gif")
            with open(os.path.join(OUT, "external", fn), "wb") as f:
                f.write(b)
            out.setdefault("images", {})[key] = {"file": f"external/{fn}", "url": url, "page": page_url, "what": what}
            print("image", key, "from", url)
            return
        except Exception:
            continue
    print("image", key, "not available")


Y = NOW.year
image("nmme_nino34", ["/products/NMME/current/images/nino34.rescaling.ENSMEAN.png"], f"{CPC}/products/NMME/current/plume.html",
      "NMME Niño 3.4 forecast: each model's ensemble mean, bias-corrected (traditional Niño 3.4)")
polar = f"{CPC}/products/stratosphere/polar/polar.shtml"
image("vortex_area", ["/products/stratosphere/polar/gif_files/vtx_sh.png"], polar,
      "Southern Hemisphere polar vortex area on the 450 K surface (CFSv2 analysis)")
image("psc_area", ["/products/stratosphere/polar/gif_files/psc_sh.png"], polar,
      "Area colder than −78 °C on the 450 K surface (polar stratospheric clouds possible)")
image("heat_flux", [f"/products/stratosphere/polar/gif_files/time_series_cfsr_vt_100mb_{Y}_SH.png",
                    f"/products/stratosphere/polar/gif_files/time_series_cfsr_vt_100mb_{Y - 1}_SH.png"], polar,
      "Eddy heat flux v′T′ at 100 hPa, 45–75°S: planetary-wave forcing of the vortex")
image("ozone_hole", [f"/products/stratosphere/polar/gif_files/ozone_hole_{Y}_N20.png",
                     f"/products/stratosphere/polar/gif_files/ozone_hole_{Y - 1}_N20.png"], polar,
      "Antarctic ozone hole area (total ozone below 220 DU), NOAA-20 OMPS")

# ---------------------------------------------------------------------------
# ECMWF SEAS5 Niño plume (ECMWF open charts, CC BY 4.0). The chart page itself is behind bot
# protection, so ask ECMWF's open-charts API, which is meant for scripts: it returns JSON whose
# data.link.href is the current PNG. The product's default chart is the relative Niño 3.4 plume
# (anomalies against ERA5 1991-2020); a guessed region parameter returned 404, so none is sent.
# ---------------------------------------------------------------------------
ECMWF_API = "https://charts.ecmwf.int/opencharts-api/v1/products/seasonal_system5_nino_plumes/"


def ecmwf_get(url, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": "aus-climate-drivers (github.com/samuelmarcus-cell/aus-climate-drivers)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read()
    return b if binary else json.loads(b)


for q in ("",):   # the default chart is the relative Niño 3.4 plume (checked 9 Dec 2026)
    try:
        j = ecmwf_get(ECMWF_API + q)
        href = j["data"]["link"]["href"]
        b = ecmwf_get(href, binary=True)
        if not b.startswith(b"\x89PNG"):
            raise ValueError("not a PNG")
        with open(os.path.join(OUT, "external", "ecmwf_nino34.png"), "wb") as f:
            f.write(b)
        out.setdefault("images", {})["ecmwf_nino34"] = {
            "file": "external/ecmwf_nino34.png", "url": href, "api": ECMWF_API + q,
            "page": "https://charts.ecmwf.int/products/seasonal_system5_nino_plumes",
            "licence": j.get("meta", {}).get("licence", "CC-BY-4.0"), "copyright": j.get("meta", {}).get("copyright", ""),
            "what": "ECMWF SEAS5 relative Niño 3.4 plume: bias-corrected ensemble members, anomalies vs ERA5 1991-2020"}
        print("image ecmwf_nino34 from", ECMWF_API + q, "->", href, "| top-level keys:", sorted(j))
        break
    except Exception as e:
        print("ECMWF plume", repr(q), "failed:", e)


# ---------------------------------------------------------------------------
# ECMWF SEAS5 Indian Ocean Dipole plume, as published by the Copernicus Climate Change Service (C3S).
# The same open-charts API serves C3S charts: area=iod gives the DMI (west minus east box) with the
# two pole boxes below it. Copernicus products are free to reuse with attribution (checked 10 Dec 2026).
# ---------------------------------------------------------------------------
C3S_IOD_API = "https://charts.ecmwf.int/opencharts-api/v1/products/c3s_seasonal_plume_ecmf/?area=iod"
try:
    j = ecmwf_get(C3S_IOD_API)
    href = j["data"]["link"]["href"]
    b = ecmwf_get(href, binary=True)
    if not b.startswith(b"\x89PNG"):
        raise ValueError("not a PNG")
    with open(os.path.join(OUT, "external", "c3s_iod.png"), "wb") as f:
        f.write(b)
    out.setdefault("images", {})["c3s_iod"] = {
        "file": "external/c3s_iod.png", "url": href, "api": C3S_IOD_API,
        "page": "https://climate.copernicus.eu/charts/packages/c3s_seasonal/products/c3s_seasonal_plume_ecmf?area=iod&type=plume",
        "licence": "Licence to Use Copernicus Products",
        "what": "ECMWF SEAS5 Dipole Mode Index plume (C3S): ensemble members, anomalies vs 1993-2016, ERA5 observed"}
    print("image c3s_iod from", C3S_IOD_API, "->", href)
except Exception as e:
    print("C3S IOD plume failed:", e)


# ---------------------------------------------------------------------------
# The Bureau of Meteorology's own monthly SOI (Troup method), from its public anonymous FTP server.
# The file is an HTML page holding a plain table: year, then 12 monthly values.
# ---------------------------------------------------------------------------
def parse_bom_soi(text):
    rows = []
    for line in text.splitlines():
        p = line.split()
        if len(p) >= 2 and re.fullmatch(r"\d{4}", p[0]) and all(re.fullmatch(r"-?\d+(\.\d+)?", x) for x in p[1:13]):
            for m, v in enumerate(p[1:13], 1):
                rows.append({"date": f"{p[0]}-{m:02d}-15", "soi": float(v)})
    return rows


BOM_SOI = "ftp://ftp.bom.gov.au/anon/home/ncc/www/sco/soi/soiplaintext.html"
try:
    soi_rows = parse_bom_soi(fetch(BOM_SOI))
    if len(soi_rows) > 100:
        out["bom_soi"] = {"url": BOM_SOI, "rows": soi_rows[-48:]}
        print("BoM SOI to", soi_rows[-1]["date"], soi_rows[-1]["soi"])
except Exception as e:
    print("BoM SOI skipped:", e)

# ---------------------------------------------------------------------------
# NOAA CPC MJO time-longitude (Hovmoller) charts, as published (US Government work, free to reuse)
# ---------------------------------------------------------------------------
mjo_page = f"{CPC}/products/precip/CWlink/MJO/mjo.shtml"
image("olr_hov", ["/products/intraseasonal/olr_hov_last180days_2.gif"], mjo_page,
      "Time-longitude section of OLR anomalies, 5S-5N, last 180 days (NOAA CPC)")
image("vp200_hov", ["/products/intraseasonal/tlon_vpot_web_2.gif"], mjo_page,
      "Time-longitude section of 200-hPa velocity potential anomalies, 5S-5N (NOAA CPC)")


# ---------------------------------------------------------------------------
# Polar vortex strength: zonal-mean zonal wind at 60S, 10 hPa (NASA Ozone Watch; MERRA-2, then GEOS FP)
# The yearly file has each day's value with the 1979-(last year) percentiles for that day.
# ---------------------------------------------------------------------------
OZ = "https://ozonewatch.gsfc.nasa.gov/meteorology/figures/merra2/wind/u60s_10_{y}_merra2.txt"


def parse_oz(txt):
    """Header fields and daily rows of one yearly Ozone Watch wind file."""
    head, rows = {}, []
    for line in txt.splitlines():
        if ":" in line and not line[:4].isdigit():
            k, v = line.split(":", 1)
            head[k.strip()] = v.strip()
        elif line[:4].isdigit():
            p = line.split()
            vals = [float(x) for x in p[1:9]]
            rows.append({"date": p[0], "u": None if vals[0] <= -9990 else vals[0], "min": vals[1], "p10": vals[2],
                         "p30": vals[3], "mean": vals[4], "p70": vals[5], "p90": vals[6], "max": vals[7],
                         "fcst": int(p[9]) if len(p) > 9 else 0})
    return head, rows


# Each successful download is also kept in the cache, so when Ozone Watch cannot be reached (it sometimes
# refuses or times out on GitHub's servers) the page shows the last copy with its own, older date.
for y in (NOW.year, NOW.year - 1):
    keep = os.path.join(CACHE, f"ozonewatch_u60s_10_{y}.txt")
    try:
        txt, from_cache = fetch(OZ.format(y=y)), False
        with open(keep, "w") as f:
            f.write(txt)
    except Exception as e:
        print("vortex wind download failed:", e)
        if not os.path.exists(keep):
            continue
        txt, from_cache = open(keep).read(), True
    head, rows = parse_oz(txt)
    if sum(r["u"] is not None for r in rows) < 30:
        continue
    out["vortex_u60_10"] = {"url": OZ.format(y=y), "page": "https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html",
                            "source": head.get("Source", ""), "climatology": head.get("Climatology", ""), "rows": rows,
                            "from_cache": from_cache}
    last = [r for r in rows if r["u"] is not None and not r["fcst"]][-1]     # last observed day, not forecast
    print(f"vortex wind 60S 10 hPa: {last['date']} {last['u']} m/s (mean {last['mean']})" + (" [cached copy]" if from_cache else ""))
    break

# ---------------------------------------------------------------------------
# Spring vortex history: October-November mean of the daily 60S, 10 hPa zonal wind (MERRA-2,
# NASA Ozone Watch), one value per year since 1980. Past years never change, so each is
# downloaded once and kept in the cache; the current year is added once its November is complete.
# ---------------------------------------------------------------------------
def on_mean(txt):
    """Oct-Nov mean of the analysed (not forecast) daily wind in one yearly Ozone Watch file, and its day count."""
    vals = []
    for line in txt.splitlines():
        if line[:4].isdigit():
            p = line.split()
            u, fc = float(p[1]), (int(p[9]) if len(p) > 9 else 0)
            if p[0][5:7] in ("10", "11") and u > -9990 and fc == 0:
                vals.append(u)
    return (sum(vals) / len(vals), len(vals)) if vals else (None, 0)


vpath = os.path.join(CACHE, "vortex_u60_10_octnov.csv")
vhist = {}
if os.path.exists(vpath):
    for line in open(vpath).read().splitlines()[1:]:
        y, u, n = line.split(",")
        vhist[int(y)] = (float(u), int(n))
# This year's October-November is complete once early December's files include all of November.
last_full = NOW.year if (NOW.month == 12 and NOW.day >= 3) else NOW.year - 1
got = 0
for y in range(1980, last_full + 1):
    if y in vhist and vhist[y][1] >= 61:
        continue
    try:
        u, n = on_mean(fetch(OZ.format(y=y)))
        if u is not None and n >= 55:
            vhist[y] = (round(u, 3), n)
            got += 1
    except Exception as e:
        print(f"vortex history {y} skipped:", e)
if got:
    with open(vpath, "w") as f:
        f.write("year,u_octnov,days\n" + "".join(f"{y},{u},{n}\n" for y, (u, n) in sorted(vhist.items())))
if vhist:
    out["vortex_octnov"] = {"url": OZ.format(y="{year}"), "page": "https://ozonewatch.gsfc.nasa.gov/meteorology/SH.html",
                            "what": "October-November mean zonal-mean zonal wind at 60S, 10 hPa (MERRA-2; analysed days only), m/s",
                            "rows": [{"year": y, "u": u, "days": n} for y, (u, n) in sorted(vhist.items())]}
    print(f"vortex Oct-Nov history: {len(vhist)} years ({min(vhist)}-{max(vhist)}), {got} downloaded")


# ---------------------------------------------------------------------------
# What keeps SAM going: the spring vortex and SAM, 1980 onward.
#   1. correlation of the Oct-Nov vortex wind with SAM in each month from October to March
#      (October and November overlap the vortex average; December onward are later months);
#   2. Oct-Nov vortex anomaly against the following December-February SAM, year by year;
#   3. SAM's own month-to-month persistence: correlation of each month with the next.
# Pearson r with two-sided p; "detrended" removes a linear trend from both series first, since the
# ozone hole has strengthened the spring vortex and pushed summer SAM positive over the same years.
# ---------------------------------------------------------------------------
try:
    import numpy as np
    from scipy import stats
    sam_rows = json.load(open(os.path.join(OUT, "sam_monthly.json")))["rows"]
    SAM = {(int(r["date"][:4]), int(r["date"][5:7])): r["sam"] for r in sam_rows if r["sam"] is not None}
    V = {y: u for y, (u, n) in vhist.items()}
    base = [V[y] for y in range(1991, 2021) if y in V]
    clim = sum(base) / len(base)

    def rpair(x, y, yrs):
        x, y, yrs = np.array(x), np.array(y), np.array(yrs, float)
        r, p_ = stats.pearsonr(x, y)
        dx = x - np.polyval(np.polyfit(yrs, x, 1), yrs)
        dy = y - np.polyval(np.polyfit(yrs, y, 1), yrs)
        rd, pd_ = stats.pearsonr(dx, dy)
        return {"r": round(float(r), 2), "p": round(float(p_), 4), "r_detrended": round(float(rd), 2),
                "p_detrended": round(float(pd_), 4), "n": int(len(x)), "first": int(yrs.min()), "last": int(yrs.max())}

    def rcrit(n):
        t = stats.t.ppf(0.975, n - 2)
        return round(float(t / (t * t + n - 2) ** 0.5), 2)

    lagged = []
    for lab, dy, m in [("Oct", 0, 10), ("Nov", 0, 11), ("Dec", 0, 12), ("Jan", 1, 1), ("Feb", 1, 2), ("Mar", 1, 3)]:
        yrs = [y for y in sorted(V) if (y + dy, m) in SAM]
        lagged.append({"month": lab, "overlap": m in (10, 11), **rpair([V[y] for y in yrs], [SAM[(y + dy, m)] for y in yrs], yrs)})
    sc_yrs = [y for y in sorted(V) if all(k in SAM for k in [(y, 12), (y + 1, 1), (y + 1, 2)])]
    scatter = [{"year": y, "vortex_anom": round(V[y] - clim, 1),
                "sam_djf": round((SAM[(y, 12)] + SAM[(y + 1, 1)] + SAM[(y + 1, 2)]) / 3, 2)} for y in sc_yrs]
    djf = rpair([r["vortex_anom"] for r in scatter], [r["sam_djf"] for r in scatter], sc_yrs)
    slope, icept = np.polyfit([r["vortex_anom"] for r in scatter], [r["sam_djf"] for r in scatter], 1)
    persist = []
    for m in range(1, 13):
        yrs = [y for y in range(1979, NOW.year + 1) if (y, m) in SAM and (y + (m == 12), m % 12 + 1) in SAM]
        x = [SAM[(y, m)] for y in yrs]
        y2 = [SAM[(y + (m == 12), m % 12 + 1)] for y in yrs]
        r, p_ = stats.pearsonr(x, y2)
        persist.append({"month": m, "r": round(float(r), 2), "p": round(float(p_), 4), "n": len(yrs)})
    yr_now = max(V)
    anom_now = round(V[yr_now] - clim, 1)
    out["sam_strat"] = {
        "what": "Spring (Oct-Nov) 60S 10 hPa wind from NASA Ozone Watch (MERRA-2) against CPC's monthly AAO (SAM) index",
        "clim_octnov": round(clim, 1), "clim_period": "1991-2020",
        "lagged": lagged, "r_crit_lagged": rcrit(lagged[0]["n"]),
        "scatter": scatter, "djf": djf, "fit": [round(float(slope), 4), round(float(icept), 3)], "r_crit_djf": rcrit(djf["n"]),
        "persistence": persist, "r_crit_persist": rcrit(min(r["n"] for r in persist)),
        "now": {"year": yr_now, "vortex_anom": anom_now, "u": round(V[yr_now], 1),
                "rank_strongest": int(sum(1 for y in V if V[y] > V[yr_now]) + 1), "of": len(V)}}
    print(f"SAM and the vortex: DJF r={djf['r']} (detrended {djf['r_detrended']}), n={djf['n']}; {yr_now} Oct-Nov {anom_now:+} m/s")
except Exception as e:
    print("SAM-vortex analysis skipped:", e)


with open(os.path.join(OUT, "outlooks.json"), "w") as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
