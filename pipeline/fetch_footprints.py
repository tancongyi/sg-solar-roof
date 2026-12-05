"""Fetch and normalize building footprints from Overture Maps (GeoParquet)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import overturemaps
import pyarrow.parquet as pq
from pyproj import Transformer
import shapely
from shapely.geometry import Polygon, MultiPolygon, mapping

from config import CACHE_DIR, MIN_ROOF_AREA_M2, PILOT_BBOX

# WGS84 -> Singapore SVY21 (EPSG:3414) for accurate metric area calculations
_TRANSFORMER_SVY21 = Transformer.from_crs("EPSG:4326", "EPSG:3414", always_xy=True)


def _overture_cache_path(bbox: tuple[float, float, float, float]) -> Path:
    slug = "_".join(f"{coord:.4f}" for coord in bbox)
    return CACHE_DIR / f"overture_{slug}.parquet"


def _classify_overture_building(subtype: str | None, bclass: str | None) -> str:
    st = (subtype or "").lower()
    bc = (bclass or "").lower()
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
    if st == "residential" or bc in {
        "apartments",
        "residential",
        "house",
        "terrace",
        "detached",
        "dormitory",
        "semidetached_house",
    }:
        return "Residential"
    if st in {"education", "civic", "medical", "religious", "transportation", "military"}:
        return "Institutional"
    return "Industrial / Other"


def infer_western_subzone(lat: float, lon: float) -> str:
    """Assign a readable industrial estate label within the Western Corridor."""
    if lat < 1.292:
        return "Tuas South Industrial"
    if lon < 103.642:
        return "Tuas Industrial Estate"
    if lon < 103.668:
        return "Gul / Pioneer Industrial"
    if lon < 103.690:
        return "Joo Koon / Benoi Industrial"
    if lat > 1.320:
        return "Boon Lay / Tukang Industrial"
    return "Jurong / Penjuru Industrial"


def _round_coords(coords: Any, precision: int = 6) -> Any:
    """Recursively round GeoJSON coordinate tuples to keep file size compact (~11cm precision)."""
    if isinstance(coords, (list, tuple)):
        if coords and isinstance(coords[0], (int, float)):
            return [round(float(c), precision) for c in coords]
        return [_round_coords(c, precision) for c in coords]
    return coords


def _compact_geojson_geometry(geom: Polygon | MultiPolygon) -> dict[str, Any]:
    raw = mapping(geom)
    return {
        "type": raw["type"],
        "coordinates": _round_coords(raw["coordinates"], precision=6),
    }


def fetch_pilot_footprints(
    bbox: tuple[float, float, float, float] = PILOT_BBOX,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    """
    Load building footprints from Overture Maps S3 GeoParquet (cached locally).

    bbox is (south, west, north, east); Overture expects (west, south, east, north).
    """
    cache_path = _overture_cache_path(bbox)
    if use_cache and cache_path.exists():
        table = pq.read_table(cache_path)
    else:
        south, west, north, east = bbox
        reader = overturemaps.record_batch_reader(
            "building",
            bbox=(west, south, east, north),
        )
        if reader is None:
            return []
        table = reader.read_all()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, cache_path)

    ids = table["id"].to_pylist()
    names_list = table["names"].to_pylist()
    sources_list = table["sources"].to_pylist()
    is_underground_list = table["is_underground"].to_pylist()
    subtypes = table["subtype"].to_pylist()
    classes = table["class"].to_pylist()
    heights = table["height"].to_pylist()

    geoms = shapely.from_wkb(table["geometry"].to_numpy())

    # Vectorized WGS84 -> SVY21 coordinate transform for fast metric area calculation
    geoms_svy21 = shapely.transform(
        geoms,
        lambda coords: np.column_stack(_TRANSFORMER_SVY21.transform(coords[:, 0], coords[:, 1])),
    )
    areas_m2 = shapely.area(geoms_svy21)

    buildings: list[dict[str, Any]] = []
    for idx, geom in enumerate(geoms):
        if is_underground_list[idx]:
            continue
        area_m2 = float(areas_m2[idx])
        if np.isnan(area_m2) or area_m2 < MIN_ROOF_AREA_M2:
            continue
        if geom is None or geom.is_empty:
            continue
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty or geom.geom_type not in {"Polygon", "MultiPolygon"}:
            continue

        gers_id = str(ids[idx])
        names_obj = names_list[idx]
        primary_name = (names_obj.get("primary") or "").strip() if isinstance(names_obj, dict) else ""

        srcs = sources_list[idx] or []
        top_src = srcs[0] if srcs else {}
        source_dataset = top_src.get("dataset") or "Overture Maps"
        source_record_id = top_src.get("record_id") or ""

        centroid = geom.centroid
        subzone = infer_western_subzone(centroid.y, centroid.x)
        height_val = heights[idx]

        buildings.append(
            {
                "id": gers_id,
                "source_dataset": source_dataset,
                "source_record_id": source_record_id,
                "geometry": _compact_geojson_geometry(geom),
                "polygon": geom,
                "centroid": (centroid.y, centroid.x),  # (lat, lon)
                "subzone": subzone,
                "roof_area_m2": round(area_m2, 1),
                "height_m": round(float(height_val), 1) if height_val is not None else None,
                "building_type": _classify_overture_building(subtypes[idx], classes[idx]),
                "osm_has_solar_tag": False,
                "building_name": primary_name,
                "address": "",
                "postal_code": "",
            }
        )

    buildings.sort(key=lambda b: b["roof_area_m2"], reverse=True)
    return buildings
