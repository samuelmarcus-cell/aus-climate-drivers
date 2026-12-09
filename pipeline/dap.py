"""
Small helpers for reading NOAA PSL data through OPeNDAP (ASCII responses), shared by
drivers_pipeline.py and maps.py. Standard library plus numpy.
"""
import re, datetime as dt, urllib.request
import numpy as np

THREDDS = "https://psl.noaa.gov/thredds/dodsC/Datasets/"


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


def _url(ds):
    """A NOAA PSL dataset path, or a full OPeNDAP address on another server (e.g. NCI for AGCD)."""
    return ds if ds.startswith("http") else THREDDS + ds


def dap_coord(ds, name):
    """Read a 1-D coordinate (lat, lon, time, level) of an OPeNDAP dataset as numpy."""
    txt = get(f"{_url(ds)}.ascii?{name}")
    body = txt.split("---------------------------------------------", 1)[1]
    nums = body.split("\n", 2)[2]
    return np.array([float(v) for v in re.split(r"[,\s]+", nums.strip()) if v])


def dap_grid(ds, var, slices):
    """Read var[slices] (a list of 'a:b' or 'a:s:b' index strings) through OPeNDAP ASCII."""
    q = "".join(f"[{s}]" for s in slices)
    txt = get(f"{_url(ds)}.ascii?{var}{q}", timeout=600)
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


def days_since_1800(t):
    return [dt.datetime(1800, 1, 1) + dt.timedelta(days=float(x)) for x in t]


def hours_since_1800(t):
    return [dt.datetime(1800, 1, 1) + dt.timedelta(hours=float(x)) for x in t]


