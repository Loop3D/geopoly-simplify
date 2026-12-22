# Changelog

## v1.0.1 (2026-12-23)

Version used in Joshi, Jessell and Lindsay, "Topology-preserving subsampling of geological
maps for multiscale 3D modelling" (Geoscientific Model Development).

### Added
- `method="coverage_simplify"` in `vector_simplify_file_two_stage`, and the function
  `vector_simplify_coverage`: GEOS coverage simplification (`shapely.coverage_simplify`,
  `simplify_boundary=True`) with tolerance = sqrt(threshold), on the raw input with no
  Stage 0 pre-processing or pinning. Needs Shapely >= 2.1 on GEOS >= 3.12.
- `geopoly_metrics.py`: per-unit 2D metrics (`unit_metrics`), fault coincidence and junction
  retention (`fault_topology_reference`, `fault_topology_metrics`) and model-suite
  cardinality and Shannon entropy (`suite_cardinality_entropy`), as defined in the paper.
- CHANGELOG.md.

### Fixed
- `.zenodo.json`: invalid JSON (trailing comma); affiliations added.
- README: citation DOI and year, BibTeX brace, method count, removed the reference to a
  missing examples script.

### Unchanged
- Decimation, Douglas-Peucker, Douglas-Peucker TP, Bend Simplify, Visvalingam-Whyatt and
  Modified Visvalingam-Whyatt give identical output to v1.0.0.
