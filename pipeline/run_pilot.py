"""Mainland Singapore end-to-end batch pipeline (Overture + HDB + YOLOv8s-seg GPU + PMTiles)."""

from __future__ import annotations

import argparse

from config import OUTPUT_INDEX_JSON_PATH, OUTPUT_PMTILES_PATH, PILOT_BBOX, PILOT_NAME
from detector import assign_solar_detections_to_buildings, run_supertile_gpu_inference
from enrichment import compute_solar_potential, enrich_buildings_with_addresses
from fetch_footprints import fetch_mainland_footprints
from pmtiles_builder import (
    build_pmtiles_from_parquet,
    save_enriched_parquet_and_ndjson,
    write_tabular_index_json,
)
from tiles import compute_adaptive_supertiles, prefetch_supertile_tiles


def run_pipeline(max_buildings: int | None = None, no_cache: bool = False) -> None:
    print(f"[1/6] Loading Mainland Singapore Overture footprints, Regions, Planning Areas & HDB tags...")
    buildings = fetch_mainland_footprints(bbox=PILOT_BBOX, use_cache=not no_cache)
    buildings.sort(key=lambda b: b["roof_area_m2"], reverse=True)
    if max_buildings:
        buildings = buildings[:max_buildings]
    print(f"      Ready to process {len(buildings):,} Mainland SG roofs.")

    print("[2/6] Spatial-joining Singapore countrywide addresses & postal codes (Overture Maps)...")
    enrich_buildings_with_addresses(buildings, bbox=PILOT_BBOX)
    for b in buildings:
        b.update(compute_solar_potential(b["roof_area_m2"], b["building_type"], b["is_hdb"]))

    print("[3/6] Computing adaptive multi-scale supertiles & prefetching aerial imagery...")
    supertiles = compute_adaptive_supertiles(buildings)
    print(f"      {len(supertiles):,} unique 512x512 supertiles cover all {len(buildings):,} roofs.")
    total_tiles, failed_tiles = prefetch_supertile_tiles(supertiles)
    print(f"      {total_tiles:,} constituent 256x256 tiles ready ({failed_tiles:,} failed).")

    print("[4/6] Running batched GPU YOLOv8s-seg solar array segmentation & roof intersection...")
    solar_detections = run_supertile_gpu_inference(supertiles)
    assign_solar_detections_to_buildings(buildings, solar_detections)

    print("[5/6] Saving enriched Parquet, NDJSON feature store, and compact tabular JSON index...")
    save_enriched_parquet_and_ndjson(buildings)
    meta = write_tabular_index_json(buildings)
    idx_mb = OUTPUT_INDEX_JSON_PATH.stat().st_size / 1048576.0
    print(f"      Wrote {OUTPUT_INDEX_JSON_PATH} ({idx_mb:.2f} MB).")

    print(f"[6/6] Building Hilbert-clustered PMTiles vector archive ({OUTPUT_PMTILES_PATH.name})...")
    build_pmtiles_from_parquet()

    print("\n=== Mainland Singapore Solar Pipeline Complete ===")
    print(f"  Region Scope:           {PILOT_NAME}")
    print(f"  Total Roofs (>=50 m²):  {meta['total_buildings']:,} (including {meta['hdb_count']:,} HDB blocks)")
    print(f"  Solar Installed:        {meta['solar_installed_count']:,}")
    print(f"  Un-paneled Leads:       {meta['unpaneled_leads_count']:,}")
    print(f"  Private Lead Potential: {meta['private_lead_potential_mwp']:,.2f} MWp")
    print(f"  Total Lead Potential:   {meta['total_lead_potential_mwp']:,.2f} MWp (incl. HDB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Mainland Singapore Solar Roofs pipeline.")
    parser.add_argument("--max-buildings", type=int, default=None, help="Limit number of buildings for quick smoke tests")
    parser.add_argument("--no-cache", action="store_true", help="Re-download Overture footprints")
    args = parser.parse_args()
    run_pipeline(max_buildings=args.max_buildings, no_cache=args.no_cache)
