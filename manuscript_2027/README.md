# CCETC 2027 August manuscript reproduction

This package accompanies the checked August 2022 Dadu–Qambar manuscript. The figures in `figures/` are the exact images embedded in the checked manuscript. The tables in `data/` retain the numerical precision of the frozen outputs. See `source_manifest.json` for their provenance and SHA-256 hashes.

## Reproduce the summary calculations

From this directory, using Python 3.11 or later:

```sh
python scripts/reproduce.py --output reproduced
```

This checks the terrain partitions, shared-domain confusion counts and scores, mechanism totals and the assessed no-slope additions. It writes `reproduced/summary.json`. The included summary check passed locally.

For the supporting charts:

```sh
python -m pip install -r requirements.txt
python scripts/plot_summaries.py
```

The charts use the same source counts and definitions as the manuscript. Rendering and typography may differ from the embedded exports.

## Spatial processing

The `methods/` directory preserves the study drivers for the synthetic patch checks, 5° control, 3° and 7° scenarios, attribution, reference agreement, no-slope comparison and distance calculation. These scripts were written for the original project directory layout. Their presence alone does not recreate the spatial rasters. The source manifest identifies the original project paths. Run them only after restoring the corresponding project layout and frozen inputs.

Required spatial inputs include JBASE01_R01_masks.tif, JBASE01_R01_diagnostics.tif, the aligned UNOSAT Product 3342 raster and the accepted J2 control and scenario outputs. They are large and are excluded from this package. The 5° control must pass full array comparison before interpreting alternatives. Preserve the original inputs and use fresh output directories. Refer to the repository's `docs/reproduction.md` for acquisition and alignment of the earlier Stage 6 inputs. JBASE01_R01 additionally requires the frozen J1 export and J1 grid and band conventions. A fresh Earth Engine export can differ in file bytes and must be checked against the archived control.

## Interpretation

The 20 m grid uses EPSG:32642. Slope exclusion precedes eight connected patch cleanup with a minimum of 25 cells. The 5° map contains 8,851.8960 km² on 24,420.3296 km² of paired-valid observations. Reference comparison uses 16,496.0248 km². UNOSAT observed 27 August and Sentinel-2 used 29 and 31 August. Agreement with this partial, earlier reference does not establish accuracy.

The historical Stage 7 control is 8,852.0372 km². Its 0.1412 km² difference from the fixed-grid control remains unresolved. The historical sensitivity screen uses its own controls. The no-slope scenario was reconstructed locally from frozen candidates. Exact cloud equivalence for the alternative slope scenarios remains unverified. Original Otsu calibration histograms were unavailable.

## Figure guide

Figure 1 shows geographic context and valid domains. Figure 2 is a workflow diagram. Figure 3 shows shared reference agreement. Figure 4 aggregates changed cells into 1 km squares for display. Figure 5 separates assessment coverage from flood-labelled shares. Figure A1 shows interval-scaled historical responses. The original figure images are provided for exact comparison. Rebuilding spatial maps requires the excluded rasters and contextual boundary data. The older repository figures use a different layout.

Third party satellite and reference data retain their source terms. Check those terms before redistribution. The manuscript itself and large source rasters are excluded.
