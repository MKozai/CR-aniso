"""ERA5 and GDAS temperature [K] on pressure levels at the nearest 1 deg grid point.

Command line: download and extract, then write one CSV file per point
    python temperature.py era5 2005-01-01 2005-01-31 --tokyo=35.68,139.77 --paris=48.86,2.35
    python temperature.py gdas 2005-01-01 2005-01-31 --tokyo=35.68,139.77 --paris=48.86,2.35
    Add --hours=1 for hourly ERA5.

Python
    points = {"tokyo": (35.68, 139.77), "paris": (48.86, 2.35)}
    download_era5("2005-01-01", "2005-01-31")               # global files, usable for any point
    era5 = extract_era5(points, "2005-01-01", "2005-01-31")   # {name: DataFrame}
    (download_gdas and extract_gdas work the same way)

    DataFrame: rows = UTC time, columns = pressure level in hPa (float)
    df.attrs["grid_point"] = (lat, lon) of the grid point actually used

Setup: pip install "cdsapi>=0.7.7" pygrib pandas requests fire
       ERA5 needs a CDS API key in ~/.cdsapirc and the licence accepted on the CDS website.

Notes
- 6-hourly by default; `hours` sets the time step (ERA5 is hourly, GDAS is 6-hourly).
- Times not available are NaN. Finished downloads are skipped.
- Each file is read once for all points, so pass all points together.
- Levels below the ground are extrapolated, not real air temperatures.
- attrs are not written to CSV, so put the grid point in the file name if you need it.
ERA5 (37 levels, 1940 to about 5 days ago)
- The CDS interpolates the 0.25 deg data to 1 deg. About 600 MB per month,
  7 GB per year if 6-hourly, and 6 times as much if hourly.
- One request per calendar month, even for a short period. The CDS queue can be slow.
  ECMWF asks users to send requests one at a time, so do not run this in parallel.
- Recent data are incomplete or preliminary (finalized after 2-3 months). A month is
  downloaded again if its file is older than 1 day, until 100 days after the month ends.
GDAS (NCEP FNL from NCAR GDEX d083002, 1999-07-30 18 UTC to about 1 day ago)
- 20-40 MB per file, i.e. 30-55 GB of transfer per year. Only temperature is kept.
- The model and the set of levels changed over the years: be careful with trends.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cdsapi
import fire
import numpy as np
import pandas as pd
import pygrib
import requests

ERA5_LEVELS = [1, 2, 3, 5, 7, 10, 20, 30, 50, 70, 100, 125, 150, 175, 200, 225, 250, 300, 350, 400,
               450, 500, 550, 600, 650, 700, 750, 775, 800, 825, 850, 875, 900, 925, 950, 975, 1000]
GDAS_URL = "https://osdf-director.osg-htc.org/ncar/gdex/d083002"


# ---------------------------------------------------------------- ERA5

def download_era5(start, end, hours=6, folder="era5_files"):
    Path(folder).mkdir(exist_ok=True)
    now = pd.Timestamp.now("UTC").tz_localize(None)
    for month, path in _era5_paths(start, end, hours, folder):
        if path.exists():
            saved = pd.Timestamp(path.stat().st_mtime, unit="s")
            final = saved > month.end_time + pd.Timedelta(days=100)
            if final or now - saved < pd.Timedelta(days=1):
                continue
        last = min(month.end_time, now - pd.Timedelta(days=5))
        if last < month.start_time:
            print("Not available yet:", month)
            continue
        part = path.with_name(path.name + ".part")
        cdsapi.Client().retrieve("reanalysis-era5-pressure-levels", {
            "product_type": ["reanalysis"],
            "variable": ["temperature"],
            "pressure_level": [str(p) for p in ERA5_LEVELS],
            "year": [f"{month.year}"],
            "month": [f"{month.month:02d}"],
            "day": [f"{d:02d}" for d in range(1, last.day + 1)],
            "time": [f"{h:02d}:00" for h in range(0, 24, hours)],
            "grid": [1.0, 1.0],
            "data_format": "grib",
            "download_format": "unarchived",
        }, str(part))
        part.replace(path)


def extract_era5(points, start, end, hours=6, folder="era5_files"):
    return _extract([path for _, path in _era5_paths(start, end, hours, folder)], points, start, end, hours)


def _era5_paths(start, end, hours, folder):
    """List of (month, file path)."""
    return [(m, Path(folder) / f"era5_1deg_{hours}h_{m}.grib") for m in pd.period_range(start, end, freq="M")]


# ---------------------------------------------------------------- GDAS

def download_gdas(start, end, hours=6, folder="gdas_files"):
    Path(folder).mkdir(exist_ok=True)
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda t: _download_gdas_file(t, folder), _times(start, end, hours)))


def extract_gdas(points, start, end, hours=6, folder="gdas_files"):
    return _extract([_gdas_path(folder, t) for t in _times(start, end, hours)], points, start, end, hours)


def _download_gdas_file(t, folder):
    path = _gdas_path(folder, t)
    if path.exists():
        return
    r = requests.get(f"{GDAS_URL}/{path.suffix[1:]}/{t:%Y/%Y.%m}/{path.name}", timeout=120)
    if r.status_code == 404:
        print("Not in the archive:", path.name)
        return
    r.raise_for_status()
    part = path.with_name(path.name + ".part")
    part.write_bytes(r.content)
    with pygrib.open(str(part)) as grbs:  # keep only temperature on pressure levels
        path.write_bytes(b"".join(g.tostring() for g in grbs
                                  if g.shortName == "t" and g.typeOfLevel.startswith("isobaricIn")))
    part.unlink()
    print("Saved:", path.name)


def _gdas_path(folder, t):
    kind = "grib1" if t < pd.Timestamp("2007-12-06 12:00") else "grib2"
    return Path(folder) / f"fnl_{t:%Y%m%d_%H}_00.{kind}"


# ---------------------------------------------------------------- shared

def _extract(paths, points, start, end, hours):
    """Return {name: DataFrame} for points = {name: (lat, lon)}."""
    rows = {name: {} for name in points}
    grid = {name: None for name in points}
    for path in paths:
        if not path.exists():
            continue
        with pygrib.open(str(path)) as grbs:
            index = None
            for grb in grbs:
                if index is None:  # the grid is the same for the whole file
                    lats, lons = grb.latlons()
                    index = {name: _nearest(lats, lons, *p) for name, p in points.items()}
                    grid = {name: (float(lats[i]), float((lons[i] + 180) % 360 - 180))
                            for name, i in index.items()}
                values, level = grb.values, _level(grb)
                for name, i in index.items():
                    rows[name].setdefault(grb.validDate, {})[level] = values[i]
    return {name: _table(rows[name], _times(start, end, hours), grid[name]) for name in points}


def _nearest(lats, lons, lat, lon):
    """Array index of the grid point nearest to (lat, lon)."""
    dlat, dlon = lats - lat, (lons - lon + 180) % 360 - 180
    return np.unravel_index(np.argmin(dlat**2 + (dlon * np.cos(np.radians(lat)))**2), lats.shape)


def _times(start, end, hours):
    return pd.date_range(start, pd.Timestamp(end) + pd.Timedelta(hours=24 - hours), freq=f"{hours}h")


def _level(grb):
    """Pressure in hPa (levels above 1 hPa are stored in Pa)."""
    return grb.level / 100 if grb.typeOfLevel == "isobaricInPa" else float(grb.level)


def _table(rows, times, grid_point):
    df = pd.DataFrame.from_dict(rows, orient="index").reindex(times).sort_index(axis=1)
    df.attrs["grid_point"] = grid_point
    return df


# ---------------------------------------------------------------- command line

def main(source, start, end, hours=6, out=".", **points):
    """Save temperature as one CSV file per point.

    source: era5 or gdas
    start, end: YYYY-MM-DD (UTC, end included)
    hours: time step, e.g. 1, 3 or 6 for era5; 6, 12 or 24 for gdas
    out: folder for the CSV files
    points: --NAME=LAT,LON for each point
    """
    if not points:
        raise ValueError("give at least one point: --NAME=LAT,LON")
    if hours not in (1, 2, 3, 4, 6, 8, 12, 24) or (source == "gdas" and hours % 6):
        raise ValueError("hours must divide 24, and be 6, 12 or 24 for gdas")
    if source == "era5":
        download_era5(start, end, hours)
        tables = extract_era5(points, start, end, hours)
    elif source == "gdas":
        download_gdas(start, end, hours)
        tables = extract_gdas(points, start, end, hours)
    else:
        raise ValueError("source must be era5 or gdas")
    for name, df in tables.items():
        _save_csv(df, f"{source}_{hours}h_{name}", start, end, out)


def _save_csv(df, name, start, end, out):
    if df.empty:
        print("No data:", name)
        return
    lat, lon = df.attrs["grid_point"]
    Path(out).mkdir(parents=True, exist_ok=True)
    path = Path(out) / f"{name}_{lat}_{lon}_{start}_{end}.csv"
    df.round(2).to_csv(path, index_label="time_utc")
    print("Wrote:", path)


if __name__ == "__main__":
    fire.Fire(main)
