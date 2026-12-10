"""Bulk local Singapore address spatial join (Overture Maps) and category-aware solar sizing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import overturemaps
import pyarrow.parquet as pq
import shapely
from shapely import STRtree

from config import (
    CACHE_DIR,
    CO2_KG_PER_KWH,
    COMMERCIAL_TARIFF_SGD_PER_KWH,
    PILOT_BBOX,
    POWER_DENSITY_KWP_PER_M2,
    SPECIFIC_YIELD_KWH_PER_KWP,
    USABLE_RATIO_COMMERCIAL_INDUSTRIAL,
    USABLE_RATIO_HDB,
    USABLE_RATIO_LANDED_RESIDENTIAL,
)
from fetch_footprints import project_to_svy21


def _load_overture_sg_addresses(bbox: tuple[float, float, float, float] = PILOT_BBOX):
    cpath: Path = CACHE_DIR / "overture_sg_addresses.parquet"
    if cpath.exists():
        table = pq.read_table(cpath)
    else:
        south, west, north, east = bbox
        reader = overturemaps.record_batch_reader("address", bbox=(west, south, east, north))
        if reader is None:
            return None
        table = reader.read_all()
        cpath.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, cpath)
    return table


def enrich_buildings_with_addresses(
    buildings: list[dict[str, Any]],
    bbox: tuple[float, float, float, float] = PILOT_BBOX,
    max_nearest_dist_m: float = 28.0,
) -> None:
    """
    Spatially join Singapore Overture address points onto building footprints in-place.
    Populates `address`, `postal_code`, and fills missing `building_name` from address `unit`.
    """
    table = _load_overture_sg_addresses(bbox)
    if table is None or table.num_rows == 0:
        for b in buildings:
            b.setdefault("address", b["planning_area"])
            b.setdefault("postal_code", "")
        return

    countries = table["country"].to_pylist()
    numbers = table["number"].to_pylist()
    streets = table["street"].to_pylist()
    units = table["unit"].to_pylist()
    postcodes = table["postcode"].to_pylist()
    addr_geoms = shapely.from_wkb(table["geometry"].to_numpy())

    sg_indices = [
        i for i, c in enumerate(countries)
        if c == "SG" and addr_geoms[i] is not None and not addr_geoms[i].is_empty
    ]
    print(f"      Loaded {len(sg_indices):,} Singapore address points from Overture Maps.")

    pts_wgs84 = addr_geoms[sg_indices]
    pts_svy21 = project_to_svy21(pts_wgs84)

    addr_records: list[tuple[str, str, str]] = []
    for raw_i in sg_indices:
        num = (str(numbers[raw_i]).strip() if numbers[raw_i] else "")
        if num == "NIL":
            num = ""
        st = (str(streets[raw_i]).strip() if streets[raw_i] else "")
        if st == "NIL":
            st = ""
        full_addr = " ".join(p for p in [num, st] if p).title()

        unit_val = (str(units[raw_i]).strip() if units[raw_i] else "")
        if unit_val in {"NIL", "NULL", "NONE"}:
            unit_val = ""
        else:
            unit_val = unit_val.title()

        pc = (str(postcodes[raw_i]).strip() if postcodes[raw_i] else "")
        if pc in {"NIL", "NULL", "NONE"}:
            pc = ""
        addr_records.append((full_addr, pc, unit_val))

    # Project building polygons to SVY21 meters for exact point-in-polygon + 28m nearest match
    bldg_polys_wgs84 = np.array([b["polygon"] for b in buildings], dtype=object)
    bldg_polys_svy21 = project_to_svy21(bldg_polys_wgs84)

    addr_tree = STRtree(pts_svy21)

    # Step A: Exact point-inside-polygon match
    matched_addr_idx = np.full(len(buildings), -1, dtype=np.int32)
    b_hits, a_hits = addr_tree.query(bldg_polys_svy21, predicate="intersects")
    for bi, ai in zip(b_hits, a_hits):
        if matched_addr_idx[bi] == -1:
            matched_addr_idx[bi] = ai
        else:
            # Prefer record that has both postal code and building unit name
            cur_a, cur_p, cur_u = addr_records[matched_addr_idx[bi]]
            new_a, new_p, new_u = addr_records[ai]
            if (bool(new_p) and not bool(cur_p)) or (bool(new_u) and not bool(cur_u)):
                matched_addr_idx[bi] = ai

    # Step B: Nearest address within 28m for buildings without an interior address point
    unmatched_b = np.nonzero(matched_addr_idx == -1)[0]
    if len(unmatched_b) > 0:
        near_b, near_a = addr_tree.query_nearest(
            bldg_polys_svy21[unmatched_b],
            max_distance=max_nearest_dist_m,
            all_matches=False,
        )
        for local_bi, ai in zip(near_b, near_a):
            matched_addr_idx[unmatched_b[local_bi]] = ai

    matched_count = int(np.sum(matched_addr_idx >= 0))
    print(f"      Matched street/postal addresses onto {matched_count:,} / {len(buildings):,} roofs ({matched_count * 100.0 / max(1, len(buildings)):.1f}%).")

    for i, b in enumerate(buildings):
        ai = int(matched_addr_idx[i])
        pa = b["planning_area"]
        short_id = b["id"][:8].upper()
        if ai >= 0:
            full_addr, pc, unit_val = addr_records[ai]
            b["address"] = full_addr or pa
            b["postal_code"] = pc
            if not b["building_name"]:
                if unit_val:
                    b["building_name"] = unit_val
                elif full_addr:
                    b["building_name"] = f"Blk {full_addr}" if b["is_hdb"] else full_addr
                else:
                    b["building_name"] = f"{pa} #{short_id}"
        else:
            b["address"] = pa
            b["postal_code"] = ""
            if not b["building_name"]:
                b["building_name"] = f"{pa} #{short_id}"


def compute_solar_potential(roof_area_m2: float, building_type: str, is_hdb: bool) -> dict[str, Any]:
    """Compute Singapore solar sizing metrics with building-category-specific usable ratios."""
    if is_hdb or building_type == "HDB":
        usable_ratio = USABLE_RATIO_HDB
    elif building_type in {"Landed Residential", "Private Condo / Apt"}:
        usable_ratio = USABLE_RATIO_LANDED_RESIDENTIAL
    else:
        usable_ratio = USABLE_RATIO_COMMERCIAL_INDUSTRIAL

    usable_area_m2 = round(roof_area_m2 * usable_ratio, 1)
    potential_kwp = round(usable_area_m2 * POWER_DENSITY_KWP_PER_M2, 1)
    annual_kwh = round(potential_kwp * SPECIFIC_YIELD_KWH_PER_KWP)
    annual_savings_sgd = round(annual_kwh * COMMERCIAL_TARIFF_SGD_PER_KWH)
    annual_co2_tons = round((annual_kwh * CO2_KG_PER_KWH) / 1000.0, 1)

    return {
        "usable_ratio": usable_ratio,
        "usable_area_m2": usable_area_m2,
        "potential_kwp": potential_kwp,
        "annual_kwh": annual_kwh,
        "annual_savings_sgd": annual_savings_sgd,
        "annual_co2_tons": annual_co2_tons,
    }
