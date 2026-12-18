[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25369187.svg)](https://doi.org/10.5281/zenodo.25369187)

Please follow the license and cite the DOI when you use this software.

# CR-aniso
Programs to analyze cosmic-ray anisotropies and density mainly observed by the Global Muon Detector Network (GMDN).

GMDN data and descriptions: http://hdl.handle.net/10091/0002001448

## Contents
### my_modules
- spherical_harmonics.py: Functions handling anisotropy in spherical harmonics.
  - Libraries: fire, numpy, pandarallel, pandas, pyshtools, pyspedas, pytplot, scipy.
  - geo_to_gse(): Convert spherical harmonics from the geocentric (GEO) coordinate system to the Geocentric Solar Ecliptic (GSE) coordinate system.
- gmdn.py: Functions to handle GMDN data in  NASA's CDF format in the remote repository. This will be integrated into IUGONET and its SPEDAS plugin in the near future.
- utils.py: Utilities used by some programs above.
### tmss
- temperature.py: Download ERA5 and GDAS temperatures on pressure levels and extract them at the 1 deg grid points nearest to given locations.
  - Libraries: cdsapi, fire, numpy, pandas, pygrib, requests.
- tmss.py: Calculate the mass-weighted temperature (T_MSS) from the CSV files of temperature.py, for correcting the temperature effect on muon count rates (see [de Mendonça et al., 2016](https://doi.org/10.3847/0004-637X/830/2/88)).
  - Libraries: fire, numpy, pandas.
### GEO_to_GSE_demo.ipynb
  Demonstration to convert spherical harmonics from the GEO to the GSE coordinate system.
### SPEDAS_demo.ipynb
  Demonstration to use GMDN data in CDF and SPEDAS by gmdn.py.

## How to use

### tmss

1. **Setup**

   ```bash
   pip install "cdsapi>=0.7.7" pygrib pandas requests fire
   cd tmss
   ```

   ERA5 also needs a [Climate Data Store (CDS)](https://cds.climate.copernicus.eu/) API key in `~/.cdsapirc` and the dataset licence accepted on the CDS website. GDAS needs no key.

2. **Get temperatures**

   Give the data source (`era5` or `gdas`), the start and end dates (UTC, end included), and one or more points as `--NAME=LAT,LON`:

   ```bash
   python temperature.py era5 2005-01-01 2005-01-31 --tokyo=35.68,139.77 --paris=48.86,2.35
   python temperature.py gdas 2005-01-01 2005-01-31 --tokyo=35.68,139.77 --paris=48.86,2.35
   ```

   This writes one CSV file per point, e.g. `era5_6h_tokyo_36.0_140.0_2005-01-01_2005-01-31.csv` (rows: UTC time, columns: pressure level in hPa, values: temperature in K). The numbers after the name are the latitude and longitude of the grid point used.

   Options:
   - `--hours`: time step in hours (default: 6). ERA5 is available hourly (`--hours=1`), GDAS 6-hourly.
   - `--out`: output folder for the CSV files (default: current folder).

   The downloaded global files are large (ERA5: about 600 MB per month if 6-hourly; GDAS: 20-40 MB per file, one file per time step). They are kept in `era5_files/` and `gdas_files/` and reused in later runs, also for other points.

3. **Calculate T_MSS**

   ```bash
   python tmss.py era5_6h_tokyo_36.0_140.0_2005-01-01_2005-01-31.csv
   ```

   This writes `tmss_era5_6h_tokyo_36.0_140.0_2005-01-01_2005-01-31.csv` with the column `T_MSS_K` [K].

   Options:
   - `--p_bottom`, `--p_top`: pressure range in hPa, both included (default: 950 hPa to the highest level in the file).
   - `--out`: output folder (default: same as the input file).

   The highest level differs between ERA5 and GDAS, and between years in GDAS. Set `--p_top` to the same value when comparing them.

See the description at the top of each program for more details.

## License

These programs are released under the MIT License.

They use the following third-party libraries with individual licenses:

- [NumPy](https://numpy.org/) (BSD 3-Clause)
- [Pandas](https://pandas.pydata.org/) (BSD 3-Clause)
- [SciPy](https://scipy.org/) (BSD 3-Clause)
- [matplotlib](https://matplotlib.org/) (BSD 3-Clause)
- [PySHTOOLS](https://shtools.oca.eu/) (BSD 3-Clause)
- [pandarallel](https://github.com/nalepae/pandarallel) (MIT)
- [PySPEDAS](https://github.com/spedas/pyspedas) (MIT)
- [pytplot](https://github.com/MAVENSDC/pytplot) (MIT)
- [pygrib](https://github.com/jswhit/pygrib) (MIT AND (Apache 2.0 OR BSD 2-Clause))
- [Fire](https://github.com/google/python-fire) (Apache 2.0)
- [cdsapi](https://github.com/ecmwf/cdsapi) (Apache 2.0)
- [Requests](https://github.com/psf/requests) (Apache 2.0)

Please refer to each library's repository for license details.
