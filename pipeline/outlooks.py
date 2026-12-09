"""
Forecasts and stratosphere products published by NOAA CPC, for the climate drivers page.

    python pipeline/outlooks.py dashboard_data

Writes dashboard_data/outlooks.json and copies images to dashboard_data/external/:

  ENSO outlook   CPC's official probabilities of La Niña / neutral / El Niño for the next nine
                 overlapping seasons, and of each strength category, both on the relative index
                 (RONI) CPC has used since February 2026. Read from the tables on CPC's pages.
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
os.makedirs(os.path.join(OUT, "external"), exist_ok=True)
CPC = "https://www.cpc.ncep.noaa.gov"
NOW = dt.datetime.now(dt.timezone.utc)
out = {"fetched": NOW.strftime("%Y-%m-%d %H:%M UTC")}


def fetch(url, binary=False):
    with urllib.request.urlopen(url, timeout=60) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "replace")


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

with open(os.path.join(OUT, "outlooks.json"), "w") as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
