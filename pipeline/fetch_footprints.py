"""Load Mainland Singapore Overture buildings, URA Regions/Planning Areas, land use, and HDB flags."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import overturemaps
import pyarrow.parquet as pq
from pyproj import Transformer
import shapely
from shapely import STRtree
from shapely.geometry import shape

from config import (
    CACHE_DIR,
    EXCLUDED_PLANNING_AREAS,
    HDB_MASTERPLAN_GEOJSON_PATH,
    MIN_ROOF_AREA_M2,
    PILOT_BBOX,
)

# WGS84 -> Singapore SVY21 (EPSG:3414) for exact metric geometry operations
_TO_SVY21 = Transformer.from_crs("EPSG:4326", "EPSG:3414", always_xy=True)


def project_to_svy21(geoms: np.ndarray | Any) -> Any:
    """Vectorized coordinate projection from EPSG:4326 to EPSG:3414 (SVY21 meters)."""
    return shapely.transform(
        geoms,
        lambda xy: np.column_stack(_TO_SVY21.transform(xy[:, 0], xy[:, 1])),
    )


def _fetch_overture_table(overture_type: str, bbox: tuple[float, float, float, float], cache_name: str):
    cpath: Path = CACHE_DIR / cache_name
    if cpath.exists():
        return pq.read_table(cpath)
    south, west, north, east = bbox
    reader = overturemaps.record_batch_reader(overture_type, bbox=(west, south, east, north))
    if reader is None:
        raise RuntimeError(f"Overture returned empty reader for {overture_type}")
    table = reader.read_all()
    cpath.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, cpath)
    return table


def load_mainland_divisions(bbox: tuple[float, float, float, float] = PILOT_BBOX) -> dict[str, Any]:
    """
    Load Singapore's 5 Regions and 52 Mainland Planning Areas from Overture division_area,
    building a clean Mainland Singapore polygon mask that excludes offshore islands and Malaysia.
    """
    table = _fetch_overture_table("division_area", bbox, "overture_sg_division_areas.parquet")
    countries = table["country"].to_pylist()
    subtypes = table["subtype"].to_pylist()
    classes = table["class"].to_pylist()
    names = [n.get("primary", "") if isinstance(n, dict) else "" for n in table["names"].to_pylist()]
    geoms = shapely.from_wkb(table["geometry"].to_numpy())

    planning_polys = []
    planning_names = []
    excluded_polys = []
    region_polys = []
    region_names = []

    for c, st, cl, nm, g in zip(countries, subtypes, classes, names, geoms):
        if c != "SG" or cl != "land" or g is None or g.is_empty:
            continue
        if st == "county" and nm:
            if nm in EXCLUDED_PLANNING_AREAS:
                excluded_polys.append(g)
            else:
                planning_polys.append(g)
                planning_names.append(nm)
        elif st == "region" and nm:
            # Normalize e.g. 'North-east Region' -> 'North-East Region'
            clean_region = nm.replace("North-east", "North-East")
            region_polys.append(g)
            region_names.append(clean_region)

    if not planning_polys:
        raise RuntimeError("No Mainland Singapore planning areas found in Overture division_area!")

    for p in planning_polys:
        shapely.prepare(p)
    for p in region_polys:
        shapely.prepare(p)

    return {
        "planning_tree": STRtree(planning_polys),
        "planning_polys": planning_polys,
        "planning_names": planning_names,
        "region_tree": STRtree(region_polys),
        "region_polys": region_polys,
        "region_names": region_names,
    }


def load_landuse_index(bbox: tuple[float, float, float, float] = PILOT_BBOX) -> tuple[STRtree, list[str]]:
    """Load Overture land_use polygons in Singapore to classify untagged ML footprints accurately."""
    table = _fetch_overture_table("land_use", bbox, "overture_sg_landuse.parquet")
    subtypes = table["subtype"].to_pylist()
    geoms = shapely.from_wkb(table["geometry"].to_numpy())

    valid_geoms = []
    valid_subtypes = []
    for st, g in zip(subtypes, geoms):
        if not st or g is None or g.is_empty:
            continue
        if g.geom_type in {"Polygon", "MultiPolygon"}:
            shapely.prepare(g)
            valid_geoms.append(g)
            valid_subtypes.append(st.lower())

    return STRtree(valid_geoms), valid_subtypes


def load_hdb_tree() -> STRtree | None:
    """Build an STRtree from MasterPlan2019Buildinglayer.geojson (14,355 HDB / public housing blocks)."""
    if not HDB_MASTERPLAN_GEOJSON_PATH.exists():
        print(f"      Warning: {HDB_MASTERPLAN_GEOJSON_PATH} not found; skipping HDB polygon join.")
        return None

    with open(HDB_MASTERPLAN_GEOJSON_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)

    polys = []
    for feat in raw.get("features", []):
        geom_obj = feat.get("geometry")
        if not geom_obj:
            continue
        g = shape(geom_obj)
        if not g.is_empty:
            shapely.prepare(g)
            polys.append(g)

    return STRtree(polys) if polys else None


def _classify_building(
    is_hdb: bool,
    subtype: str | None,
    bclass: str | None,
    landuse_subtype: str | None,
    area_m2: float,
) -> str:
    if is_hdb:
        return "HDB"

    st = (subtype or "").lower()
    bc = (bclass or "").lower()
    lu = (landuse_subtype or "").lower()

    if st in {"industrial", "agricultural"} or bc in {
        "industrial",
        "warehouse",
        "factory",
        "manufacture",
        "hangar",
        "storage_tank",
    }:
        return "Industrial"

    if st in {"commercial", "entertainment"} or bc in {
        "commercial",
        "retail",
        "office",
        "supermarket",
        "hotel",
    }:
        return "Commercial"

    if st in {"education", "civic", "medical", "religious", "transportation", "military"}:
        return "Institutional"

    if st == "residential" or bc in {
        "house",
        "detached",
        "terrace",
        "semidetached_house",
        "bungalow",
        "residential",
        "apartments",
        "dormitory",
    }:
        if bc in {"apartments", "dormitory"} or area_m2 >= 750.0:
            return "Private Condo / Apt"
        return "Landed Residential"

    # Fallback using Overture land_use context + footprint scale
    if lu in {"industrial", "port", "quarry", "landfill"}:
        return "Industrial"
    if lu in {"commercial", "retail"}:
        return "Commercial"
    if lu in {"education", "medical", "military", "religious", "civic", "institutional", "transportation"}:
        return "Institutional"
    if lu == "residential":
        return "Private Condo / Apt" if area_m2 >= 750.0 else "Landed Residential"

    # Size-based heuristic if neither building tag nor land_use tag is present
    if area_m2 < 400.0:
        return "Landed Residential"
    if area_m2 >= 1200.0:
        return "Industrial"
    return "Commercial"


def fetch_mainland_footprints(
    bbox: tuple[float, float, float, float] = PILOT_BBOX,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    """
    Fetch Overture building footprints across Mainland Singapore (>= 50 m^2),
    tagged with Region, URA Planning Area, Land Use, and HDB status.
    """
    cache_name = "overture_sg_mainland_raw_buildings.parquet"
    cpath = CACHE_DIR / cache_name
    if use_cache and cpath.exists():
        table = pq.read_table(cpath)
    else:
        table = _fetch_overture_table("building", bbox, cache_name)

    print(f"      Loaded {table.num_rows:,} raw Overture building rows in bbox; filtering to Mainland SG...")
    divisions = load_mainland_divisions(bbox)
    pa_tree: STRtree = divisions["planning_tree"]
    pa_names: list[str] = divisions["planning_names"]

    geoms = shapely.from_wkb(table["geometry"].to_numpy())
    is_underground = np.array(table["is_underground"].to_pylist(), dtype=bool)

    # Fast STRtree point-in-polygon clip against the 52 prepared Mainland Planning Areas
    centroids = shapely.centroid(geoms)
    hit_b, hit_pa = pa_tree.query(centroids, predicate="intersects")
    pa_idx_per_raw = np.full(len(centroids), -1, dtype=np.int32)
    pa_idx_per_raw[hit_b] = hit_pa

    in_mainland = (~is_underground) & (pa_idx_per_raw >= 0)
    keep_indices = np.nonzero(in_mainland)[0]

    kept_geoms = geoms[keep_indices]
    kept_svy21 = project_to_svy21(kept_geoms)
    areas_m2 = shapely.area(kept_svy21)

    size_mask = areas_m2 >= MIN_ROOF_AREA_M2
    final_indices = keep_indices[size_mask]
    final_geoms = kept_geoms[size_mask]
    final_areas = areas_m2[size_mask]
    final_centroids = centroids[final_indices]
    pa_assigned = [pa_names[int(pa_idx_per_raw[i])] for i in final_indices]

    print(f"      {len(final_indices):,} Mainland SG roofs >= {MIN_ROOF_AREA_M2:.0f} m^2. Running spatial joins...")

    reg_tree: STRtree = divisions["region_tree"]
    reg_names: list[str] = divisions["region_names"]
    reg_assigned = ["Central Region"] * len(final_centroids)
    b_idx, r_idx = reg_tree.query(final_centroids, predicate="intersects")
    for bi, ri in zip(b_idx.tolist(), r_idx.tolist()):
        reg_assigned[bi] = reg_names[ri]
    hit_reg_set = set(b_idx.tolist())
    missing_reg = [i for i in range(len(reg_assigned)) if i not in hit_reg_set]
    if missing_reg:
        nearest_ri = reg_tree.nearest(final_centroids[missing_reg])
        for idx_pos, ri in zip(missing_reg, nearest_ri.tolist()):
            reg_assigned[idx_pos] = reg_names[int(ri)]

    # 2. Land-use context join
    print("      Joining Overture land_use polygons...")
    lu_tree, lu_subtypes = load_landuse_index(bbox)
    lu_assigned: list[str | None] = [None] * len(final_centroids)
    b_idx, l_idx = lu_tree.query(final_centroids, predicate="intersects")
    for bi, li in zip(b_idx.tolist(), l_idx.tolist()):
        if lu_assigned[bi] is None:
            lu_assigned[bi] = lu_subtypes[li]

    # 3. HDB polygon spatial match (MasterPlan2019Buildinglayer.geojson)
    print("      Matching HDB footprints from MasterPlan2019Buildinglayer.geojson...")
    hdb_flags = np.zeros(len(final_centroids), dtype=bool)
    hdb_tree = load_hdb_tree()
    if hdb_tree is not None:
        # Case A: Overture building centroid falls inside an HDB polygon
        b_hit, _ = hdb_tree.query(final_centroids, predicate="intersects")
        hdb_flags[b_hit] = True
        # Case B: HDB block centroid falls inside a multi-wing Overture building polygon
        hdb_centroids = shapely.centroid(hdb_tree.geometries)
        bldg_tree = STRtree(final_geoms)
        _, b_hit2 = bldg_tree.query(hdb_centroids, predicate="intersects")
        hdb_flags[b_hit2] = True

    # Extract attributes from Overture columns
    ids_col = table["id"].to_pylist()
    names_col = table["names"].to_pylist()
    sources_col = table["sources"].to_pylist()
    subtypes_col = table["subtype"].to_pylist()
    classes_col = table["class"].to_pylist()
    heights_col = table["height"].to_pylist()

    buildings: list[dict[str, Any]] = []
    for pos, raw_idx in enumerate(final_indices):
        geom = final_geoms[pos]
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty or geom.geom_type not in {"Polygon", "MultiPolygon"}:
            continue

        gers_id = str(ids_col[raw_idx])
        names_obj = names_col[raw_idx]
        primary_name = (names_obj.get("primary") or "").strip() if isinstance(names_obj, dict) else ""

        srcs = sources_col[raw_idx] or []
        top_src = srcs[0] if srcs else {}
        source_dataset = top_src.get("dataset") or "Overture Maps"

        is_hdb = bool(hdb_flags[pos])
        area_m2 = round(float(final_areas[pos]), 1)
        btype = _classify_building(
            is_hdb=is_hdb,
            subtype=subtypes_col[raw_idx],
            bclass=classes_col[raw_idx],
            landuse_subtype=lu_assigned[pos],
            area_m2=area_m2,
        )

        c_pt = final_centroids[pos]
        h_val = heights_col[raw_idx]

        buildings.append(
            {
                "id": gers_id,
                "source_dataset": source_dataset,
                "polygon": geom,
                "centroid": (round(float(c_pt.y), 6), round(float(c_pt.x), 6)),  # (lat, lon)
                "region": reg_assigned[pos],
                "planning_area": pa_assigned[pos],
                "is_hdb": is_hdb,
                "building_type": btype,
                "roof_area_m2": area_m2,
                "height_m": round(float(h_val), 1) if h_val is not None else None,
                "building_name": primary_name,
            }
        )

    return buildings
