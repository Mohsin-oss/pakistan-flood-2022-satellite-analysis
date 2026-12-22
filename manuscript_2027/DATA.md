# Data and grid

The study rectangle is 67.20–68.60° E, 26.40–28.10° N. The frozen JBASE01_R01
rasters have 7,014 columns and 9,478 rows, 20 m cells, EPSG:32642, and upper-left
coordinates 320440 E, 3109600 N. The raster rectangle includes cells outside the
geographic study rectangle. Reporting totals use cell centres inside the study
rectangle and paired-valid observations.

The export uses COPERNICUS/S2_SR_HARMONIZED, GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED
and USGS/SRTMGL1_003. Background dates were 6, 11, 18 and 26 May and 7, 17 and
27 June 2022. Event dates were 29 and 31 August 2022.

| File | Type and nodata | Bands in order |
| --- | --- | --- |
| JBASE01_R01_masks.tif | uint8, 255 | flood, valid_observation, raw_candidate, post_slope, baseline_valid, event_valid, slope_valid |
| JBASE01_R01_diagnostics.tif | float32, −9999 | baseline_mndwi, event_mndwi, delta_mndwi, slope_degrees, baseline_valid_dates, event_valid_dates, mndwi_20220829, mndwi_20220831 |
| unosat3342_on_sentinel2_grid.tif | uint8, 255 | unosat_flood, unosat_assessed, shared_valid |

Within the paired-valid reporting area, the expected counts are 61,050,824
valid cells, 23,008,251 raw candidates, 22,441,190 after 5° slope exclusion,
and 22,129,740 after eight-connected 25-cell cleanup. Each cell represents
0.0004 km². The shared UNOSAT assessment contains 41,240,062 cells.

The large input rasters are excluded. Generate the JBASE rasters using
gee/jbase01_export.js in an authorized Earth Engine project. The file is the
archived prepared source. The exact revision executed for the frozen exports
has not been independently established. Check counts and alignment before use.
See [reproduction instructions](../docs/reproduction.md) for UNOSAT preparation
and [the workflow](README.md) for local processing.
