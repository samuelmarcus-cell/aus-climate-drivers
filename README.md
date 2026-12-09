# Australian Climate Drivers

A weekly one-page brief on the main climate drivers of Australian rainfall and temperature:
ENSO, the Indian Ocean Dipole, the Southern Annular Mode, the MJO, the subtropical ridge and
blocking, and sea surface temperatures around Australia. It also shows how seasonal rainfall
has played out in past years when ENSO combined with the IOD or SAM.

The idea came from the 21CW Weather Cafe thread *Rain during an El Niño spring*, which asked
for a "drivers dashboard" rather than a single-driver view.

## How it works

```
pipeline/drivers_pipeline.py   downloads NOAA data, computes indices  ->  dashboard_data/*.json
site/build_site.py             turns those JSON files into one page   ->  _site/index.html
.github/workflows/update.yml   runs both every week and publishes to GitHub Pages
```

Everything is plain Python (numpy and pandas for the pipeline, standard library for the page).
Every download is a read-only HTTPS request to NOAA CPC or NOAA PSL.

## Run it yourself

```bash
pip install -r requirements.txt
python pipeline/drivers_pipeline.py dashboard_data   # about 10 minutes
python site/build_site.py dashboard_data _site
open _site/index.html
```

## Data and methods

| Driver | Index | Source |
| --- | --- | --- |
| ENSO | Weekly Niño 1+2, 3, 3.4, 4 SST anomalies; ONI; SOI | NOAA CPC |
| IOD | Dipole Mode Index, weekly (OISST v2.1) and monthly (ERSSTv5), computed here | NOAA PSL |
| SAM | Antarctic Oscillation index, monthly | NOAA CPC |
| MJO | Real-time OLR MJO index (ROMI), shown in RMM convention | NOAA PSL |
| Subtropical ridge | Intensity and latitude of max zonal-mean MSLP, 145–150°E, 20–50°S | NCEP/NCAR Reanalysis 1 |
| Blocking | 0.5 × (U25 + U30 − U40 − 2U45 − U50 + U55 + U60) at 500 hPa, 140°E | NCEP/NCAR Reanalysis 1 |
| Seas | Coral Sea, Tasman Sea, NW Australian seas, SE Indian Ocean SST anomalies | ERSSTv5 |
| Rainfall | PREC/L 0.5° land analysis over regions approximating BoM's | NOAA PSL |

* Anomalies are from 1991–2020 (the ONI uses NOAA's centred 30-year bases).
* Thresholds: ENSO ±0.8 °C and IOD ±0.4 °C (Bureau of Meteorology); SAM ±1 std (monthly), ±0.5 (seasonal).
* The NCEP/NCAR Reanalysis 1 archive at NOAA PSL stopped updating in March 2026, so the ridge
  and blocking indices end there until it resumes.
* Bureau of Meteorology data files refuse automated downloads, so BoM's own IOD, SOI and RMM
  indices are not used; values here will differ slightly from BoM's.
* The rainfall composites are history, not a forecast.
