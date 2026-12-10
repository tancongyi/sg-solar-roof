"""Generate PMTiles vector tiles (via DuckDB ST_AsMVT), compact tabular JSON index, and NDJSON export store."""

from __future__ import annotations

from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
from typing import Any

import duckdb
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import write as pmtiles_write
import pyarrow as pa
import pyarrow.parquet as pq
from shapely.geometry import mapping
from tqdm import tqdm

from config import (
    ENRICHED_PARQUET_PATH,
    NDJSON_FEATURES_PATH,
    OUTPUT_INDEX_JSON_PATH,
    OUTPUT_PMTILES_PATH,
    PILOT_BBOX,
    PILOT_NAME,
)

ORIGIN_SHIFT = 20037508.342789244


def _round_coords(coords: Any, precision: int = 6) -> Any:
    if isinstance(coords, (list, tuple)):
        if coords and isinstance(coords[0], (int, float)):
            return [round(float(c), precision) for c in coords]
        return [_round_coords(c, precision) for c in coords]
    return coords


def _latlon_to_tile_xy(lat: float, lon: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    tx = int((lon + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    ty = int((1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n)
    tx = max(0, min(n - 1, tx))
    ty = max(0, min(n - 1, ty))
    return tx, ty


def _tile_bounds_3857(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y) in EPSG:3857 meters for XYZ slippy tile."""
    world_size = 2.0 * ORIGIN_SHIFT
    step = world_size / (2 ** z)
    min_x = -ORIGIN_SHIFT + x * step
    max_x = -ORIGIN_SHIFT + (x + 1) * step
    max_y = ORIGIN_SHIFT - y * step
    min_y = ORIGIN_SHIFT - (y + 1) * step
    return min_x, min_y, max_x, max_y


def save_enriched_parquet_and_ndjson(buildings: list[dict[str, Any]]) -> None:
    """Persist enriched roof records to Parquet (for DuckDB MVT) and NDJSON (for Next.js GeoJSON streaming)."""
    ENRICHED_PARQUET_PATH.parent.mkdir(parents=True, exist_ok=True)

    rows_for_arrow: dict[str, list[Any]] = {
        "id": [],
        "building_name": [],
        "address": [],
        "postal_code": [],
        "region": [],
        "planning_area": [],
        "building_type": [],
        "is_hdb": [],
        "source_dataset": [],
        "height_m": [],
        "centroid_lat": [],
        "centroid_lon": [],
        "roof_area_m2": [],
        "has_solar": [],
        "confidence": [],
        "solar_coverage_ratio": [],
        "detection_method": [],
        "usable_area_m2": [],
        "potential_kwp": [],
        "annual_kwh": [],
        "annual_savings_sgd": [],
        "annual_co2_tons": [],
        "geom_wkb": [],
    }

    with open(NDJSON_FEATURES_PATH, "w", encoding="utf-8") as nd_f:
        for b in tqdm(buildings, desc="Writing Parquet & NDJSON"):
            geom = b["polygon"]
            rows_for_arrow["id"].append(b["id"])
            rows_for_arrow["building_name"].append(b["building_name"])
            rows_for_arrow["address"].append(b["address"])
            rows_for_arrow["postal_code"].append(b["postal_code"])
            rows_for_arrow["region"].append(b["region"])
            rows_for_arrow["planning_area"].append(b["planning_area"])
            rows_for_arrow["building_type"].append(b["building_type"])
            rows_for_arrow["is_hdb"].append(bool(b["is_hdb"]))
            rows_for_arrow["source_dataset"].append(b["source_dataset"])
            rows_for_arrow["height_m"].append(b["height_m"])
            rows_for_arrow["centroid_lat"].append(b["centroid"][0])
            rows_for_arrow["centroid_lon"].append(b["centroid"][1])
            rows_for_arrow["roof_area_m2"].append(float(b["roof_area_m2"]))
            rows_for_arrow["has_solar"].append(bool(b["has_solar"]))
            rows_for_arrow["confidence"].append(float(b["confidence"]))
            rows_for_arrow["solar_coverage_ratio"].append(float(b["solar_coverage_ratio"]))
            rows_for_arrow["detection_method"].append(b["detection_method"])
            rows_for_arrow["usable_area_m2"].append(float(b["usable_area_m2"]))
            rows_for_arrow["potential_kwp"].append(float(b["potential_kwp"]))
            rows_for_arrow["annual_kwh"].append(int(b["annual_kwh"]))
            rows_for_arrow["annual_savings_sgd"].append(int(b["annual_savings_sgd"]))
            rows_for_arrow["annual_co2_tons"].append(float(b["annual_co2_tons"]))
            rows_for_arrow["geom_wkb"].append(geom.wkb)

            raw_geom = mapping(geom)
            feat = {
                "type": "Feature",
                "geometry": {
                    "type": raw_geom["type"],
                    "coordinates": _round_coords(raw_geom["coordinates"], 6),
                },
                "properties": {
                    "id": b["id"],
                    "building_name": b["building_name"],
                    "address": b["address"],
                    "postal_code": b["postal_code"],
                    "region": b["region"],
                    "planning_area": b["planning_area"],
                    "building_type": b["building_type"],
                    "is_hdb": bool(b["is_hdb"]),
                    "source_dataset": b["source_dataset"],
                    "height_m": b["height_m"],
                    "centroid_lat": b["centroid"][0],
                    "centroid_lon": b["centroid"][1],
                    "roof_area_m2": b["roof_area_m2"],
                    "has_solar": bool(b["has_solar"]),
                    "confidence": b["confidence"],
                    "solar_coverage_ratio": b["solar_coverage_ratio"],
                    "detection_method": b["detection_method"],
                    "usable_area_m2": b["usable_area_m2"],
                    "potential_kwp": b["potential_kwp"],
                    "annual_kwh": b["annual_kwh"],
                    "annual_savings_sgd": b["annual_savings_sgd"],
                    "annual_co2_tons": b["annual_co2_tons"],
                },
            }
            nd_f.write(json.dumps(feat, separators=(",", ":")) + "\n")

    arrow_table = pa.table(rows_for_arrow)
    pq.write_table(arrow_table, ENRICHED_PARQUET_PATH)


def write_tabular_index_json(buildings: list[dict[str, Any]]) -> dict[str, Any]:
    """Write compact columnar JSON index for instant frontend KPIs, filtering, search, and CSV export."""
    OUTPUT_INDEX_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)

    solar_count = sum(1 for b in buildings if b["has_solar"])
    lead_count = len(buildings) - solar_count
    hdb_count = sum(1 for b in buildings if b["is_hdb"])
    private_lead_mwp = round(
        sum(b["potential_kwp"] for b in buildings if not b["has_solar"] and not b["is_hdb"]) / 1000.0,
        2,
    )
    all_lead_mwp = round(
        sum(b["potential_kwp"] for b in buildings if not b["has_solar"]) / 1000.0,
        2,
    )

    columns = [
        "id",
        "building_name",
        "address",
        "postal_code",
        "region",
        "planning_area",
        "building_type",
        "is_hdb",
        "source_dataset",
        "height_m",
        "centroid_lat",
        "centroid_lon",
        "roof_area_m2",
        "has_solar",
        "confidence",
        "solar_coverage_ratio",
        "detection_method",
        "usable_area_m2",
        "potential_kwp",
        "annual_kwh",
        "annual_savings_sgd",
        "annual_co2_tons",
    ]

    rows = [
        [
            b["id"],
            b["building_name"],
            b["address"],
            b["postal_code"],
            b["region"],
            b["planning_area"],
            b["building_type"],
            1 if b["is_hdb"] else 0,
            b["source_dataset"],
            b["height_m"],
            b["centroid"][0],
            b["centroid"][1],
            b["roof_area_m2"],
            1 if b["has_solar"] else 0,
            b["confidence"],
            b["solar_coverage_ratio"],
            b["detection_method"],
            b["usable_area_m2"],
            b["potential_kwp"],
            b["annual_kwh"],
            b["annual_savings_sgd"],
            b["annual_co2_tons"],
        ]
        for b in buildings
    ]

    metadata = {
        "pilot_name": PILOT_NAME,
        "footprint_source": "Overture Maps + URA HDB Layer",
        "detector": "yolov8s-seg-gpu",
        "bbox": list(PILOT_BBOX),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_buildings": len(buildings),
        "solar_installed_count": solar_count,
        "unpaneled_leads_count": lead_count,
        "hdb_count": hdb_count,
        "private_lead_potential_mwp": private_lead_mwp,
        "total_lead_potential_mwp": all_lead_mwp,
    }

    payload = {
        "metadata": metadata,
        "columns": columns,
        "rows": rows,
    }
    with open(OUTPUT_INDEX_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

    return metadata


def build_pmtiles_from_parquet(
    parquet_path: Path = ENRICHED_PARQUET_PATH,
    output_pmtiles: Path = OUTPUT_PMTILES_PATH,
    bbox: tuple[float, float, float, float] = PILOT_BBOX,
    min_zoom: int = 10,
    max_zoom: int = 15,
) -> None:
    """Build a Hilbert-clustered PMTiles v3 archive from `sg_mainland_roofs.parquet` using DuckDB ST_AsMVT."""
    output_pmtiles.parent.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("LOAD spatial;")
    con.execute(
        """
        CREATE TABLE roofs_3857 AS
        SELECT
            id::VARCHAR AS id,
            has_solar::BOOLEAN AS has_solar,
            is_hdb::BOOLEAN AS is_hdb,
            region::VARCHAR AS region,
            planning_area::VARCHAR AS planning_area,
            building_type::VARCHAR AS building_type,
            roof_area_m2::DOUBLE AS roof_area_m2,
            confidence::DOUBLE AS confidence,
            g3857,
            ST_XMin(g3857) AS min_x,
            ST_XMax(g3857) AS max_x,
            ST_YMin(g3857) AS min_y,
            ST_YMax(g3857) AS max_y
        FROM (
            SELECT *,
                   ST_MakeValid(ST_Transform(ST_GeomFromWKB(geom_wkb), 'EPSG:4326', 'EPSG:3857', always_xy := true)) AS g3857
            FROM read_parquet(?)
        )
        ORDER BY min_x, min_y
        """,
        [str(parquet_path)],
    )

    south, west, north, east = bbox
    tile_jobs: list[tuple[int, int, int, int]] = []
    for z in range(min_zoom, max_zoom + 1):
        tx_min, ty_min = _latlon_to_tile_xy(north, west, z)
        tx_max, ty_max = _latlon_to_tile_xy(south, east, z)
        for tx in range(tx_min, tx_max + 1):
            for ty in range(ty_min, ty_max + 1):
                tile_jobs.append((zxy_to_tileid(z, tx, ty), z, tx, ty))

    # Sort strictly by Hilbert tile_id for clustered PMTiles v3 layout
    tile_jobs.sort(key=lambda item: item[0])

    sql = """
    SELECT ST_AsMVT(t, 'roofs', 4096, 'mvt_geom')
    FROM (
        SELECT
            id,
            has_solar,
            is_hdb,
            region,
            planning_area,
            building_type,
            roof_area_m2,
            confidence,
            ST_AsMVTGeom(
                g3857,
                ST_Extent(ST_TileEnvelope(?, ?, ?)),
                4096,
                64,
                true
            ) AS mvt_geom
        FROM roofs_3857
        WHERE max_x >= ? AND min_x <= ? AND max_y >= ? AND min_y <= ?
          AND roof_area_m2 >= ?
    ) t
    WHERE mvt_geom IS NOT NULL
    HAVING COUNT(*) > 0
    """

    written_tiles = 0
    tmp_pmtiles = output_pmtiles.with_suffix(".tmp.pmtiles")
    with pmtiles_write(str(tmp_pmtiles)) as writer:
        for tile_id, z, tx, ty in tqdm(tile_jobs, desc=f"Building PMTiles (z={min_zoom}..{max_zoom})"):
            bx0, by0, bx1, by1 = _tile_bounds_3857(z, tx, ty)
            # Slightly widen bbox by 2% for 64-px MVT clip buffer
            pad_x = (bx1 - bx0) * 0.02
            pad_y = (by1 - by0) * 0.02
            min_area = 150.0 if z == 10 else 0.0

            row = con.execute(
                sql,
                [z, tx, ty, bx0 - pad_x, bx1 + pad_x, by0 - pad_y, by1 + pad_y, min_area],
            ).fetchone()

            if row and row[0]:
                mvt_bytes = bytes(row[0])
                if len(mvt_bytes) > 0:
                    writer.write_tile(tile_id, gzip.compress(mvt_bytes, compresslevel=6))
                    written_tiles += 1

        writer.finalize(
            {
                "tile_type": TileType.MVT,
                "tile_compression": Compression.GZIP,
                "min_zoom": min_zoom,
                "max_zoom": max_zoom,
                "min_lon_e7": int(west * 1e7),
                "min_lat_e7": int(south * 1e7),
                "max_lon_e7": int(east * 1e7),
                "max_lat_e7": int(north * 1e7),
                "center_zoom": 11,
                "center_lon_e7": int(103.820 * 1e7),
                "center_lat_e7": int(1.355 * 1e7),
            },
            {
                "name": PILOT_NAME,
                "description": "Mainland Singapore rooftop solar deployment & lead potential",
                "vector_layers": [
                    {
                        "id": "roofs",
                        "minzoom": min_zoom,
                        "maxzoom": max_zoom,
                        "fields": {
                            "id": "String",
                            "has_solar": "Boolean",
                            "is_hdb": "Boolean",
                            "region": "String",
                            "planning_area": "String",
                            "building_type": "String",
                            "roof_area_m2": "Number",
                            "confidence": "Number",
                        },
                    }
                ],
            },
        )

    tmp_pmtiles.replace(output_pmtiles)
    size_mb = output_pmtiles.stat().st_size / 1048576.0
    print(f"      Wrote {written_tiles:,} non-empty vector tiles to {output_pmtiles} ({size_mb:.2f} MB).")
