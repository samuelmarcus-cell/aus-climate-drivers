# Australian Climate Drivers

**Live page: https://samuelmarcus-cell.github.io/aus-climate-drivers/** (rebuilt every Thursday morning, Australian time)

A weekly one-page brief on the main climate drivers of Australian rainfall and temperature, for
climate scientists: ENSO (with NOAA's outlook), the Indian Ocean Dipole, the Southern Annular Mode,
the MJO, the stratospheric polar vortex and sea surface temperatures around Australia. The page opens
with a strip of driver tiles (latest value, state, change and a sparkline each) and a map of every
driver, then the indicator table, then the detail for each driver; background (diagrams, evidence and
how past seasons played out) sits in its own section.

It is an independent summary built from public data, not a Bureau of Meteorology or NOAA product, and
the states it shows are not official declarations: for those, see the
[Bureau's Climate Driver Update](https://www.bom.gov.au/climate/enso/).

The code, charts and text were prepared with the help of Claude Opus 5.5, an AI model by Anthropic,
and reviewed by the author. They may contain mistakes: check key numbers against the linked sources
before you rely on them.

## How it works

```
pipeline/drivers_pipeline.py   downloads the data, computes indices    ->  dashboard_data/*.json
site/build_site.py             turns those JSON files into one page   ->  _site/index.html
.github/workflows/update.yml   runs both every week and publishes to GitHub Pages
```

Everything is plain Python (numpy and pandas for the pipeline, matplotlib for the maps, standard
library for the page). Every download is a read-only request to a public server: NOAA CPC and PSL,
NCI (the Bureau's AGCD), the Bureau's anonymous FTP server (SOI), NASA Ozone Watch and ECMWF's
open-charts API.

## Maps, forecasts and the stratosphere

Two more scripts run after the main pipeline:

- `pipeline/maps.py` draws the maps with matplotlib: the drivers map (7-day SST anomaly from OISST,
  with each driver labelled where it acts) and a GPCP tropical rainfall-anomaly map. Coastlines come
  from OISST's own land mask, so no map library is needed.
- `pipeline/outlooks.py` reads NOAA CPC's official ENSO probability tables (RONI-based), copies CPC's
  NMME plume and Southern Hemisphere stratosphere charts (polar vortex area, heat flux, polar
  stratospheric clouds, ozone hole), CPC's MJO time–longitude charts (OLR and 200 hPa velocity
  potential) ECMWF's SEAS5 relative Niño 3.4 plume and the Copernicus (C3S) chart of SEAS5's IOD plume, and records where each came from.

- `pipeline/rain_recent.py` reads SILO's monthly rainfall grids (built by the Queensland Government from
  Bureau of Meteorology station observations, CC BY 4.0), caches regional monthly series from 1900 and a
  1991–2020 grid climatology, and writes recent rainfall by region (% of average, decile) and a map of
  the last three months.

The Bureau of Meteorology's AGCD rainfall (v1.0.3, CC BY-NC 4.0, read from NCI's public THREDDS server,
1950–2024) is used for the history tables; NCI's copy ends in 2024. Recent Australian rainfall comes from SILO's grids of Bureau
observations, because the Bureau's website does not allow automated downloads (robots.txt) and the maps on
its anonymous FTP server are no longer updated. Recent temperature is not shown. `outlooks.py` also reads the Bureau's monthly SOI from its public FTP server and NASA Ozone Watch's
60°S, 10 hPa wind.

If a source stops updating, the page flags the out-of-date values in the table and in a banner at the
top rather than showing them as current.

The history section composites Bureau AGCD rainfall by driver state for spring, October–December and
summer (switchable on the page). `outlooks.py` also keeps a yearly October–November mean of NASA Ozone
Watch's 60°S, 10 hPa wind since 1980 (`cache/vortex_u60_10_octnov.csv`) and correlates it with CPC's
monthly SAM, for the "What keeps SAM going" panel: the spring vortex against each later month's SAM,
against the following summer's SAM, and SAM's own month-to-month persistence, each with r, p, n and
detrended values.

`site/schematics.py` draws the driver diagrams; `pipeline/dap.py` holds the OPeNDAP download helpers
shared by the pipeline scripts.

## The data cache

Gridded data (ERSSTv6, OISST, GPCP, and the Bureau's AGCD for 1950–2024) are reduced as soon as they arrive to small
series, such as a box-mean SST or a regional rainfall total, which are kept as CSV files in `cache/`.
Each run downloads only new months (or days), plus the last six months (ten days for daily data),
because NOAA revises recent values. The fixed 1991–2020 daily SST climatology is downloaded once. The
weekly workflow commits the updated cache with `[skip ci]`. Delete `cache/` to force a full rebuild
(about 25 minutes); a normal run takes a few minutes.

## Run it yourself

```bash
pip install -r requirements.txt
python pipeline/drivers_pipeline.py dashboard_data cache   # a few minutes with the cache
python pipeline/maps.py dashboard_data cache
python pipeline/outlooks.py dashboard_data
python site/build_site.py dashboard_data _site
open _site/index.html
```

## Data and methods

| Driver | Index | Source |
| --- | --- | --- |
| ENSO | Relative Niño 3.4 (weekly, computed here from OISST v2.1); NOAA's RONI, monthly relative Niño 3.4 and official outlook; NMME and ECMWF SEAS5 plumes; traditional Niño 3.4 for comparison; SOI (NOAA CPC and the Bureau's Troup SOI) | NOAA CPC, NOAA PSL, ECMWF, Bureau of Meteorology |
| IOD | Dipole Mode Index, weekly (OISST v2.1) and monthly (ERSSTv6), computed here; ECMWF SEAS5 DMI plume (C3S chart) | NOAA PSL, Copernicus C3S |
| SAM | Antarctic Oscillation index, monthly | NOAA CPC |
| MJO | Real-time OLR MJO index (ROMI), plotted in RMM convention (x = PC2, y = −PC1); CPC time–longitude charts of OLR and 200 hPa velocity potential | NOAA PSL, NOAA CPC |
| Polar vortex | Zonal-mean zonal wind at 60°S, 10 hPa, daily, with 1979-onward percentiles; NOAA CPC vortex, heat-flux, PSC and ozone-hole charts | NASA Ozone Watch, NOAA CPC |
| Australian rainfall | The Bureau's rainfall maps (deciles, % of average, difference from average, totals; day to 36 months), loaded from bom.gov.au by the reader's browser; last month, three months and twelve months by region (% of 1991–2020 average, decile since 1900); map of the last three months; 24 months by region | SILO (Queensland Government, from Bureau of Meteorology observations) |
| Tropical rainfall | Monthly rainfall anomaly map, Maritime Continent and western Pacific | GPCP v2.3 |
| Seas | Coral Sea, Tasman Sea, NW Australian seas, SE Indian Ocean, and the 20°S–20°N tropical mean | ERSSTv6 |
| History rainfall | AGCD v1.0.3 seasonal totals, 1950–2024, over regions approximating BoM's | Bureau of Meteorology (NCI) |

**ENSO uses relative indices.** The Bureau of Meteorology (since September 2025) and NOAA (since
February 2026) measure ENSO with relative Niño indices: the Niño 3.4 anomaly minus the 20°S–20°N
tropical-mean SST anomaly, rescaled to the traditional index's variance (L'Heureux et al. 2024,
[doi:10.1175/JCLI-D-23-0406.1](https://doi.org/10.1175/JCLI-D-23-0406.1)). This keeps background ocean
warming from inflating El Niño and hiding La Niña. The pipeline computes the scaling factor per calendar
month from ERSSTv6 (1950–2020); its monthly relative index reproduces NOAA CPC's `Rnino34` series
(r = 1.000, mean absolute difference 0.01 °C). The weekly relative index applies the same factors to
OISST v2.1. In a strong event different SST analyses disagree by a few tenths of a degree, so the
weekly index can differ from the Bureau's (GAMSSA) and from NOAA's monthly ERSST-based value; the
page states the current gap.

* Anomalies are from 1991–2020.
* Thresholds: ENSO ±0.8 °C, IOD ±0.4 °C and SAM ±1 (monthly) are the Bureau's, applied here to NOAA's
  indices (the Bureau needs values to stay beyond them before declaring an event); NOAA's own RONI
  threshold is ±0.5 °C. This page's own choices are listed under Methods on the page.
* ERSSTv5 was retired by NOAA/NCEI in June 2026; the pipeline uses ERSSTv6.
* Not included: the subtropical ridge and blocking (their source, NCEP/NCAR Reanalysis 1, ended in
  March 2026 when NCEP replaced CDAS with CORe); recent Australian rainfall and temperature (the
  Bureau's current analyses are not available to scripts, and only Bureau data is used for Australia).
* bom.gov.au refuses automated requests; the Bureau's SOI comes from its public FTP server and AGCD
  (to 2024) from NCI.
* The rainfall composites are simple averages with no significance test. ENSO and the IOD are not
  independent in spring, and long-term trends sit inside the averages. They are history, not a forecast.

## Licence and data terms

The code in this repository is released under the [MIT licence](LICENSE). The data it reads, and the
charts it copies, keep their own terms:

| Source | Terms |
| --- | --- |
| Bureau of Meteorology AGCD v1.0.3 (history tables and rainfall composites) | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): non-commercial use, with attribution |
| Bureau of Meteorology Troup SOI | [Bureau of Meteorology copyright](https://www.bom.gov.au/other/copyright.shtml) |
| SILO monthly rainfall | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), Queensland Government ([SILO](https://www.longpaddock.qld.gov.au/silo/)) |
| Copernicus C3S chart (SEAS5 IOD plume) | [Licence to Use Copernicus Products](https://apps.ecmwf.int/datasets/licences/copernicus/): free reuse; credit "Generated using Copernicus Climate Change Service information [year]" |
| ECMWF SEAS5 Niño plume | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), © ECMWF ([terms](https://apps.ecmwf.int/datasets/licences/general/)) |
| NOAA (CPC, PSL: OISST, ERSST, GPCP, ROMI, indices and charts) and NASA Ozone Watch | US Government works, public domain in the United States |
| Public Sans (fonts) | [SIL Open Font License](https://github.com/uswds/public-sans/blob/develop/LICENSE.md) |

Built by Samuel Marcus (Monash University; ARC Centre of Excellence for 21st Century Weather).
