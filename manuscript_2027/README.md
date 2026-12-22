# CCETC 2027 manuscript reproducibility package

See [data and grid](DATA.md), [table definitions](data/DICTIONARY.md) and
[reference preparation](../docs/reproduction.md). Large TIFF inputs are excluded.
The archived tables and figures are the scientific record. The portable local
workflow checks the frozen control and recomputes the terrain scenarios,
attribution, agreement, no-slope comparison and distance summary.

## Summary checks

From this directory, install `requirements.txt` in a clean Python environment.

```sh
python methods/test_patch_rule.py
python methods/test_bridge_design.py
python scripts/reproduce.py --output summary_run
python scripts/plot_summaries.py --output summary_figures
python scripts/verify_hashes.py
```

Choose new output directories for each run. The patch tests use synthetic
arrays. Earth Engine equivalence of the synthetic fixture requires its separate
cloud export and is not established by the local tests.

## Spatial workflow

1. Follow [reference preparation](../docs/reproduction.md) and the export
   instructions in [DATA.md](DATA.md). Place the two JBASE rasters together in
   an input directory and retain the aligned UNOSAT raster separately.
   After the tiled UNOSAT repair, align its GeoPackage to the JBASE mask with
   the following command from this directory.

```sh
python scripts/align_jbase_reference.py --masks JBASE_MASKS --geometry REPAIRED_GEOPACKAGE --output NEW_LOCAL_REFERENCE
```
2. Run the command below, substituting your own paths. The output directory
   must not already exist.

```sh
python scripts/spatial_workflow.py --data INPUT_DIRECTORY --reference ALIGNED_REFERENCE --output NEW_OUTPUT_DIRECTORY
```

Add `--strict-hash` to require byte identity with the frozen inputs. Without
it, grid, band, full-array 5° control, partition, count, reference and distance
checks remain mandatory. A fresh export may differ in file bytes. If a check
fails, retain the run record and investigate before interpreting alternatives.
The workflow writes tables and a run record and does not write TIFFs.
Full-grid processing and distance transforms require substantial RAM.

To rebuild the map panels, supply a context GeoJSON with a NAME_1 field and run
the following command. Context boundaries are for display only.

```sh
python scripts/plot_maps.py --data INPUT_DIRECTORY --reference ALIGNED_REFERENCE --context CONTEXT_GEOJSON --output NEW_FIGURE_DIRECTORY
```

For attribution display, use the spatial workflow's aggregate file.

```sh
python scripts/plot_attribution.py --aggregates NEW_OUTPUT_DIRECTORY/attribution_display.npz --output NEW_FIGURE_DIRECTORY
```

Figure 4 aggregates changed cells to 1 km squares for display. Scientific
counts use the original 20 m cells. The archived attribution rasters can also
be supplied with `--rasters` for comparison.

## Interpretation and provenance

UNOSAT observed 27 August and Sentinel-2 used 29 and 31 August 2022. Agreement
on the partial shared area does not establish accuracy. The historical
one-at-a-time screen has a separate control of 8,852.0372 km², differing by
0.1412 km² from the fixed-grid control. The discrepancy remains unresolved.
The exact cloud revision used for the archived JBASE exports is unverified.
The archived thresholds were retained; original calibration histograms were
unavailable. Source hashes and packaging changes are recorded in
`source_manifest.json`. Third-party data retain their source terms.
