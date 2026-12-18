"""Mass-weighted mean temperature T_MSS [K] from the CSV files of temperature.py.

    python tmss.py era5_6h_tokyo_36.0_140.0_2005-01-01_2005-01-31.csv
        -> tmss_era5_6h_tokyo_36.0_140.0_2005-01-01_2005-01-31.csv
    Options: --p_bottom=950 --p_top=10   (pressure range in hPa, both included)
             --out=results                (output folder, default: same as the input file)

    T_MSS = sum( dw_i * (T_i + T_{i+1}) / 2 ),  dw_i = (x_i - x_{i+1}) / x0,
    x_i = 1.02 * P_i [g/cm^2],  x0 = sum(x_i - x_{i+1}),  i = 1 is the lowest level.

Notes
- Default range: 950 hPa to the highest level in the file. The air above that level is ignored.
- The highest level differs between ERA5 and GDAS, and between years in GDAS.
  When comparing files, set --p_top to the same value and check the printed "Levels used".
- Missing levels are skipped, so such times are averaged over different levels than the
  others. A time without the lowest level is NaN. A warning is printed in both cases.
"""
from pathlib import Path

import fire
import numpy as np
import pandas as pd


def tmss(p, t):
    """T_MSS [K] of one profile. p: pressure [hPa], t: temperature [K]."""
    order = np.argsort(p)[::-1]  # from the lowest level upward
    x = 1.02 * np.asarray(p)[order]
    t = np.asarray(t)[order]
    dx = x[:-1] - x[1:]
    t_int = (t[:-1] + t[1:]) / 2
    return np.sum(dx / dx.sum() * t_int)


def tmss_series(df, p_bottom=950, p_top=0):
    """T_MSS for every row of a DataFrame (rows: time, columns: pressure in hPa)."""
    df = df.rename(columns=float)
    df = df[[p for p in df.columns if p_top <= p <= p_bottom]]
    if df.shape[1] < 2:
        raise ValueError(f"fewer than two levels between {p_bottom} and {p_top} hPa")
    bottom = max(df.columns)  # lowest level within the range
    print(f"Levels used: {bottom} to {min(df.columns)} hPa")
    _warn_missing(df)

    def one(row):
        row = row.dropna()
        return tmss(row.index, row.values) if bottom in row.index and len(row) > 1 else np.nan

    return df.apply(one, axis=1).rename("T_MSS_K")


def _warn_missing(df):
    """Print a warning if there are NaN values in the levels used."""
    empty = df.isna().all(axis=1)
    partial = df.isna().any(axis=1) & ~empty
    if empty.any():
        print(f"WARNING: no data at {empty.sum()} of {len(df)} times (T_MSS is NaN)")
    if partial.any():
        levels = df.columns[df[partial].isna().any()].tolist()
        times = df.index[partial]
        print(f"WARNING: some levels are missing at {partial.sum()} of {len(df)} times "
              f"({times[0]} to {times[-1]}): {levels} hPa")


def main(csv, p_bottom=950, p_top=0, out=None):
    df = pd.read_csv(csv, index_col="time_utc", parse_dates=True)
    result = tmss_series(df, p_bottom, p_top)
    folder = Path(out) if out else Path(csv).parent
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"tmss_{Path(csv).name}"
    result.to_csv(path, float_format="%.3f")
    print("Wrote:", path)


if __name__ == "__main__":
    fire.Fire(main)
