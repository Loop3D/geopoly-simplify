"""
geopoly_metrics.py  -  evaluation metrics for simplified geological maps (added in v1.0.1).

These are the metrics used by Joshi, Jessell and Lindsay, "Topology-preserving subsampling of
geological maps for multiscale 3D modelling" (Geoscientific Model Development), so the
simplification methods and the evaluation of the paper come from one released version.

Per-unit 2D metrics (paper Sect. 3.6, Table 4, Figs. 9 and S2 to S7)
    unit_metrics(original, simplified, variant="templaterule")
        compression_ratio       coordinates of simplified / original (closing vertex counted)
        length_ratio            perimeter simplified / original
        original_sinuosity      perimeter / convex-hull perimeter of the original
        simplified_sinuosity    the same for the simplified unit
        sinuosity_change        original - simplified sinuosity
        sinuosity_ratio         simplified / original sinuosity
        location_error_model    area of the symmetric difference / original perimeter (m)
        average_offset_distance mean over the original exterior segments of the mean distance
                                to the simplified exterior at 5 evenly spaced points (m)
        area_change_ratio       |area simplified - area original| / area original
    For multipart units, variant "templaterule" evaluates the last part only (as in the paper);
    "wholeunit" evaluates all parts together.

Fault coincidence and junction retention (paper Sect. 3.6, Table 5)
    fault_topology_reference(original_polygons, faults, unit_field)
    fault_topology_metrics(reference, simplified_polygons)

Model-suite uncertainty (paper Sect. 3.8, Figs. 10, 11, S8, S9)
    suite_cardinality_entropy(stack)
"""
import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

__all__ = ["METRICS", "unit_metrics", "fault_topology_reference", "fault_topology_metrics",
           "suite_cardinality_entropy"]

# ---------------------------------------------------------------------------------------------
# Per-unit 2D metrics
# ---------------------------------------------------------------------------------------------
METRICS = ["compression_ratio", "length_ratio", "original_sinuosity", "simplified_sinuosity",
           "sinuosity_change", "sinuosity_ratio", "location_error_model",
           "average_offset_distance", "area_change_ratio"]
VARIANTS = ("templaterule", "wholeunit")
OFFSET_POINTS = 5   # points per original segment for the average offset distance


def _parts(g):
    return list(getattr(g, "geoms", [g]))


def _select(g, variant):
    """Geometry evaluated for a unit: the last part (template rule) or the whole unit."""
    if g is None or g.is_empty:
        return None
    return _parts(g)[-1] if variant == "templaterule" else g


def _coords(g, variant):
    if variant == "templaterule":
        return len(g.exterior.coords)
    return int(shapely.get_num_coordinates(g))


def _average_offset(o, simplified_boundary):
    per_segment = []
    for p in _parts(o):
        c = list(p.exterior.coords)
        for a, b in zip(c[:-1], c[1:]):
            seg = LineString([a, b])
            per_segment.append(np.mean([seg.interpolate(k / (OFFSET_POINTS - 1), normalized=True)
                                        .distance(simplified_boundary) for k in range(OFFSET_POINTS)]))
    return float(np.mean(per_segment))


def _exterior_boundary(g):
    return shapely.MultiLineString([p.exterior for p in _parts(g)])


def unit_metrics(o, s, variant="templaterule"):
    """2D metrics of one map unit: original geometry o, simplified geometry s.
    The simplified rings are measured as written; invalid ones are repaired with buffer(0)
    only for the area-based metrics. Returns None values when the unit is missing."""
    o, s = _select(o, variant), _select(s, variant)
    if o is None or s is None:
        return {m: None for m in METRICS}
    s_fixed = s if s.is_valid else s.buffer(0)
    sin_o = o.length / o.convex_hull.length
    sin_s = s.length / s.convex_hull.length if s.convex_hull.length else None
    sb = _exterior_boundary(s)
    return {
        "compression_ratio": _coords(s, variant) / _coords(o, variant),
        "length_ratio": s.length / o.length,
        "original_sinuosity": sin_o,
        "simplified_sinuosity": sin_s,
        "sinuosity_change": None if sin_s is None else sin_o - sin_s,
        "sinuosity_ratio": None if sin_s is None else sin_s / sin_o,
        "location_error_model": o.symmetric_difference(s_fixed).area / o.length,
        "average_offset_distance": _average_offset(o, sb),
        "area_change_ratio": abs(s_fixed.area - o.area) / o.area,
    }


# ---------------------------------------------------------------------------------------------
# Fault coincidence and junction retention
# ---------------------------------------------------------------------------------------------
def _verts(g):
    return shapely.get_coordinates(g.boundary)


def fault_topology_reference(original, faults, unit_field="CODE", snap=0.05, tol=1.0):
    """Reference for fault_topology_metrics, from the original polygons and the fault lines
    (GeoDataFrames in the same metric CRS; pass only the faults, not fold traces).

    coincident parts: the parts of the faults within `snap` of a polygon boundary;
    nodes:            vertices shared (within `snap`) by three or more units;
    fault junctions:  ends of the coincident parts, kept only where every touching unit has a
                      vertex within `tol` in the original map."""
    units = list(original[unit_field]); O = dict(zip(units, original.geometry))
    extent = shapely.union_all(original.geometry.values)
    F = shapely.intersection(shapely.union_all(faults.geometry.values), extent)
    B0 = shapely.union_all([g.boundary for g in original.geometry])
    S0 = shapely.line_merge(shapely.intersection(F, B0.buffer(snap)))
    pts, owner = [], []
    for u in units:
        c = np.unique(np.round(_verts(O[u]), 2), axis=0); pts.append(c); owner += [u] * len(c)
    pts = np.vstack(pts); tree = STRtree(shapely.points(pts))
    nodes = {}
    for p in pts:
        us = frozenset(owner[j] for j in tree.query(Point(p).buffer(snap)))
        if len(us) >= 3:
            nodes[tuple(np.round(p, 1))] = us
    fj = {}
    for part in getattr(S0, "geoms", [S0]):
        if part.length < 1:
            continue
        for p in (part.coords[0], part.coords[-1]):
            P = Point(p); us = frozenset(u for u in units if O[u].boundary.distance(P) <= snap)
            if us:
                fj[tuple(np.round(p, 1))] = us
    vt = {u: STRtree(shapely.points(_verts(O[u]))) for u in units}
    present = lambda J: {p: us for p, us in J.items()
                         if all(len(vt[u].query(Point(p).buffer(tol))) for u in us)}
    return dict(units=units, unit_field=unit_field, coincident=S0, coincident_length=S0.length,
                fault_length=F.length, nodes=present(nodes), fault_junctions=present(fj), tol=tol)


def fault_topology_metrics(ref, simplified):
    """Percentages of the coincident fault length, nodes and fault-contact junctions kept by a
    simplified map (GeoDataFrame with the same unit field). A junction is kept when every unit
    that meets there still has a vertex within ref['tol'] of it."""
    S = dict(zip(simplified[ref["unit_field"]], simplified.geometry))
    tol = ref["tol"]
    B = shapely.union_all([g.boundary for g in simplified.geometry if g is not None and not g.is_empty])
    kept_len = shapely.intersection(ref["coincident"], B.buffer(tol)).length
    vt = {u: (STRtree(shapely.points(_verts(S[u]))) if S.get(u) is not None and not S[u].is_empty else None)
          for u in ref["units"]}
    def kept(J):
        return sum(all(vt[u] is not None and len(vt[u].query(Point(p).buffer(tol))) > 0 for u in us)
                   for p, us in J.items())
    return {"coincident_length_pct": 100 * kept_len / ref["coincident_length"],
            "nodes_kept_pct": 100 * kept(ref["nodes"]) / len(ref["nodes"]) if ref["nodes"] else None,
            "fault_junctions_kept_pct": (100 * kept(ref["fault_junctions"]) / len(ref["fault_junctions"])
                                         if ref["fault_junctions"] else None)}


# ---------------------------------------------------------------------------------------------
# Model-suite uncertainty
# ---------------------------------------------------------------------------------------------
def suite_cardinality_entropy(stack):
    """Cardinality and Shannon entropy (bits) of a model suite.
    stack: array (n_models, ...) of unit identifiers, NaN where a voxel is outside a model.
    Cardinality is the number of distinct units at a voxel; entropy is -sum p_i log2 p_i over
    the proportions p_i of models assigning each unit. Voxels with no value are NaN."""
    stack = np.asarray(stack, dtype=float)
    valid = ~np.isnan(stack); nval = valid.sum(0)
    card = np.zeros(stack.shape[1:], np.float32); ent = np.zeros(stack.shape[1:], np.float32)
    for u in np.unique(stack[valid]):
        c = (stack == u).sum(0)
        card += c > 0
        p = np.where(nval > 0, c / np.maximum(nval, 1), 0)
        ent -= np.where(p > 0, p * np.log2(p + 1e-12), 0)
    card[nval == 0] = np.nan; ent[nval == 0] = np.nan
    return card, ent
