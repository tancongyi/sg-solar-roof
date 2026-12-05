"""Batch pipeline to generate the Western Industrial Corridor GeoJSON dataset."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from tqdm import tqdm

from config import IMAGERY_ZOOM, OUTPUT_GEOJSON_PATH, PILOT_BBOX, PILOT_NAME
from detector import detect_solar_on_roof
from enrichment import OneMapEnricher, compute_solar_potential
from fetch_footprints import fetch_pilot_footprints
from tiles import crop_roof_image, prefetch_tiles


def run_pipeline(max_buildings: int | None = None, no_cache: bool = False) -> None:
    print(f"[1/5] Loading Overture Maps building footprints for {PILOT_NAME} {PILOT_BBOX}...")
    buildings = fetch_pilot_footprints(bbox=PILOT_BBOX, use_cache=not no_cache)
    if max_buildings:
        buildings = buildings[:max_buildings]
    print(f"      Found {len(buildings)} buildings >= 100 m^2.")

    print(f"[2/5] Prefetching unique zoom-{IMAGERY_ZOOM} aerial tiles in parallel...")
    total_tiles, failed_tiles = prefetch_tiles([b["polygon"] for b in buildings], zoom=IMAGERY_ZOOM)
    print(f"      {total_tiles} unique tiles required ({failed_tiles} failed).")

    print("[3/5] Enriching building addresses via OneMap...")
    enricher = OneMapEnricher()
    enricher.prefetch_buildings(buildings)

    print("[4/5] Cropping roofs & running solar panel detection...")
    features = []
    for bldg in tqdm(buildings, desc="Analyzing roofs"):
        try:
            roof_img, roof_mask = crop_roof_image(bldg["polygon"], zoom=IMAGERY_ZOOM)
            detection = detect_solar_on_roof(
                roof_img,
                roof_mask,
                osm_has_solar_tag=bldg["osm_has_solar_tag"],
            )
        except Exception as exc:
            print(f"Warning: tile/detection failed for {bldg['id']}: {exc}")
            continue

        lat, lon = bldg["centroid"]
        addr_meta = enricher.lookup(
            building_id=bldg["id"],
            lat=lat,
            lon=lon,
            fallback_name=bldg["building_name"],
            fallback_address=bldg["address"],
            fallback_postal=bldg["postal_code"],
        )
        sizing = compute_solar_potential(bldg["roof_area_m2"])
        subzone = bldg.get("subzone", "Western Industrial Corridor")
        short_id = bldg["id"][:8].upper()

        features.append(
            {
                "type": "Feature",
                "geometry": bldg["geometry"],
                "properties": {
                    "id": bldg["id"],
                    "source_dataset": bldg["source_dataset"],
                    "source_record_id": bldg["source_record_id"],
                    "building_name": addr_meta["building_name"] or f"{subzone} #{short_id}",
                    "address": addr_meta["address"] or subzone,
                    "postal_code": addr_meta["postal_code"],
                    "subzone": subzone,
                    "building_type": bldg["building_type"],
                    "height_m": bldg["height_m"],
                    "centroid_lat": round(lat, 6),
                    "centroid_lon": round(lon, 6),
                    "roof_area_m2": bldg["roof_area_m2"],
                    "has_solar": detection.has_solar,
                    "confidence": detection.confidence,
                    "solar_coverage_ratio": detection.solar_coverage_ratio,
                    "detection_method": detection.method,
                    **sizing,
                },
            }
        )

    enricher.save()

    print(f"[5/5] Writing {len(features)} features to {OUTPUT_GEOJSON_PATH}...")
    OUTPUT_GEOJSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    solar_count = sum(1 for f in features if f["properties"]["has_solar"])
    lead_count = len(features) - solar_count
    total_lead_mwp = round(
        sum(f["properties"]["potential_kwp"] for f in features if not f["properties"]["has_solar"]) / 1000.0,
        2,
    )

    geojson = {
        "type": "FeatureCollection",
        "metadata": {
            "pilot_name": PILOT_NAME,
            "footprint_source": "Overture Maps",
            "bbox": list(PILOT_BBOX),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_buildings": len(features),
            "solar_installed_count": solar_count,
            "unpaneled_leads_count": lead_count,
            "total_lead_potential_mwp": total_lead_mwp,
        },
        "features": features,
    }
    with open(OUTPUT_GEOJSON_PATH, "w", encoding="utf-8") as f:
        json.dump(geojson, f, separators=(",", ":"))

    print("Done!")
    print(f"      Total buildings:  {len(features)}")
    print(f"      Solar installed:  {solar_count}")
    print(f"      Un-paneled leads: {lead_count} ({total_lead_mwp} MWp potential)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run SG Solar Roofs pipeline.")
    parser.add_argument("--max-buildings", type=int, default=None, help="Limit number of buildings for quick runs")
    parser.add_argument("--no-cache", action="store_true", help="Ignore cached Overture footprints")
    args = parser.parse_args()
    run_pipeline(max_buildings=args.max_buildings, no_cache=args.no_cache)
