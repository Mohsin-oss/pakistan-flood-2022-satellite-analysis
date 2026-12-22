# Study table definitions

The CSV column names are preserved. In agreement tables, TP means both maps
label flood, FN means UNOSAT only, FP means Sentinel-2 only, and TN means
neither. These describe agreement on shared assessed cells and do not establish
accuracy. Precision, recall, F1 and IoU use those same labels.

In the 7° additions, `patch_single_shrink` is the historical column value for
a single patch that grew when the slope limit was relaxed. In the 3° removals
it denotes a single patch that shrank. Split lineage refers to multiple
connected pieces. The comparisons are directional and use the 5° map as control.

“Stage 7” denotes the earlier one-at-a-time sensitivity screen, which has its
own control of 8,852.0372 km². Its 0.1412 km² difference from the fixed-grid
5° control remains unresolved. Minimum patch settings are in pixels. Coverage
is assessed cells divided by all changed cells. Flood share is UNOSAT flood
cells divided by assessed changed cells.
