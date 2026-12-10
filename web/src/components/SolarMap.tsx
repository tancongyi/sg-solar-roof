"use client";

import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import type { FilterSpecification } from "maplibre-gl";
import { Protocol } from "pmtiles";
import type { BasemapMode, RoofFilterState, RoofRecord } from "@/types/roof";

interface SolarMapProps {
  recordsById: Map<string, RoofRecord>;
  filteredRecords: RoofRecord[];
  filters: RoofFilterState;
  selectedRoof: RoofRecord | null;
  onSelectRoof: (roof: RoofRecord | null) => void;
  basemap: BasemapMode;
}

// Centered over Mainland Singapore
const SG_MAINLAND_CENTER: [number, number] = [103.818, 1.355];
const SG_MAINLAND_ZOOM = 11.2;

let pmtilesProtocolRegistered = false;

function buildGpuFilter(
  filters: RoofFilterState,
  searchIds: string[] | null
): FilterSpecification | undefined {
  const clauses: unknown[] = ["all"];

  if (filters.hdbMode === "exclude_hdb") {
    clauses.push(["==", ["get", "is_hdb"], false]);
  } else if (filters.hdbMode === "hdb_only") {
    clauses.push(["==", ["get", "is_hdb"], true]);
  }

  if (filters.solarStatus === "no_solar") {
    clauses.push(["==", ["get", "has_solar"], false]);
  } else if (filters.solarStatus === "has_solar") {
    clauses.push(["==", ["get", "has_solar"], true]);
  }

  if (filters.region !== "all") {
    clauses.push(["==", ["get", "region"], filters.region]);
  }
  if (filters.planningArea !== "all") {
    clauses.push(["==", ["get", "planning_area"], filters.planningArea]);
  }
  if (filters.buildingType !== "all") {
    clauses.push(["==", ["get", "building_type"], filters.buildingType]);
  }
  if (filters.minAreaM2 > 50) {
    clauses.push([">=", ["get", "roof_area_m2"], filters.minAreaM2]);
  }
  if (filters.minConfidence > 0.25) {
    clauses.push([">=", ["get", "confidence"], filters.minConfidence]);
  }
  if (searchIds !== null) {
    clauses.push(["in", ["get", "id"], ["literal", searchIds]]);
  }

  return clauses.length > 1 ? (clauses as FilterSpecification) : undefined;
}

export function SolarMap({
  recordsById,
  filteredRecords,
  filters,
  selectedRoof,
  onSelectRoof,
  basemap,
}: SolarMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const recordsByIdRef = useRef<Map<string, RoofRecord>>(recordsById);
  recordsByIdRef.current = recordsById;

  const prevAreaKeyRef = useRef<string>(`${filters.region}|${filters.planningArea}`);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    if (!pmtilesProtocolRegistered) {
      // MapLibre 6 can't locate its worker once bundled by Next.js; serve it from /public
      // (copied there by the copy-maplibre-worker npm script).
      maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs");
      const protocol = new Protocol();
      maplibregl.addProtocol("pmtiles", protocol.tile);
      pmtilesProtocolRegistered = true;
    }

    const pmtilesUrl = `pmtiles://${window.location.origin}/data/sg_mainland_roofs.pmtiles`;

    const map = new maplibregl.Map({
      container: containerRef.current,
      center: SG_MAINLAND_CENTER,
      zoom: SG_MAINLAND_ZOOM,
      style: {
        version: 8,
        sources: {
          satellite: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            ],
            tileSize: 256,
            maxzoom: 19,
            attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
          },
          onemap: {
            type: "raster",
            tiles: ["https://www.onemap.gov.sg/maps/tiles/Satellite/{z}/{x}/{y}.png"],
            tileSize: 256,
            maxzoom: 19,
            attribution: "OneMap © contributors | Singapore Land Authority",
          },
          roofs: {
            type: "vector",
            url: pmtilesUrl,
          },
        },
        layers: [
          {
            id: "satellite-layer",
            type: "raster",
            source: "satellite",
            layout: { visibility: basemap === "satellite" ? "visible" : "none" },
          },
          {
            id: "onemap-layer",
            type: "raster",
            source: "onemap",
            layout: { visibility: basemap === "onemap" ? "visible" : "none" },
          },
          {
            id: "roofs-fill",
            type: "fill",
            source: "roofs",
            "source-layer": "roofs",
            paint: {
              "fill-color": [
                "case",
                ["==", ["get", "has_solar"], true],
                "#10b981",
                ["==", ["get", "is_hdb"], true],
                "#38bdf8",
                "#f59e0b",
              ],
              "fill-opacity": [
                "interpolate",
                ["linear"],
                ["zoom"],
                10,
                0.7,
                15,
                0.5,
              ],
            },
          },
          {
            id: "roofs-outline",
            type: "line",
            source: "roofs",
            "source-layer": "roofs",
            minzoom: 12.5,
            paint: {
              "line-color": [
                "case",
                ["==", ["get", "has_solar"], true],
                "#34d399",
                ["==", ["get", "is_hdb"], true],
                "#7dd3fc",
                "#fbbf24",
              ],
              "line-width": ["interpolate", ["linear"], ["zoom"], 12.5, 0.5, 17, 1.8],
            },
          },
          {
            id: "roofs-selected",
            type: "line",
            source: "roofs",
            "source-layer": "roofs",
            filter: ["==", ["get", "id"], ""],
            paint: {
              "line-color": "#ffffff",
              "line-width": 3,
            },
          },
        ],
      },
    });

    map.addControl(new maplibregl.NavigationControl(), "bottom-right");

    map.on("mouseenter", "roofs-fill", () => {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "roofs-fill", () => {
      map.getCanvas().style.cursor = "";
    });

    map.on("click", "roofs-fill", (e) => {
      const clickedId = e.features?.[0]?.properties?.id;
      if (!clickedId) return;
      const match = recordsByIdRef.current.get(String(clickedId)) ?? null;
      onSelectRoof(match);
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Apply GPU-accelerated MapLibre filter expression whenever filters change
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const searchIds =
      filters.search.trim().length > 0 ? filteredRecords.map((r) => r.id) : null;
    const gpuFilter = buildGpuFilter(filters, searchIds);

    const apply = () => {
      if (map.getLayer("roofs-fill")) {
        map.setFilter("roofs-fill", gpuFilter ?? null);
      }
      if (map.getLayer("roofs-outline")) {
        map.setFilter("roofs-outline", gpuFilter ?? null);
      }
    };

    if (map.isStyleLoaded()) {
      apply();
    } else {
      map.once("load", apply);
    }
  }, [filters, filteredRecords]);

  // Smoothly fly/fit bounds when Region or Planning Area dropdown changes
  useEffect(() => {
    const map = mapRef.current;
    const areaKey = `${filters.region}|${filters.planningArea}`;
    if (!map || prevAreaKeyRef.current === areaKey) return;
    prevAreaKeyRef.current = areaKey;

    if (filters.region === "all" && filters.planningArea === "all") {
      map.flyTo({ center: SG_MAINLAND_CENTER, zoom: SG_MAINLAND_ZOOM, duration: 900 });
      return;
    }
    if (filteredRecords.length === 0) return;

    const bounds = new maplibregl.LngLatBounds();
    // Sample up to 2,000 points for fast bounds calculation
    const step = Math.max(1, Math.floor(filteredRecords.length / 2000));
    for (let i = 0; i < filteredRecords.length; i += step) {
      const r = filteredRecords[i];
      bounds.extend([r.centroid_lon, r.centroid_lat]);
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: 60, maxZoom: 15.5, duration: 900 });
    }
  }, [filters.region, filters.planningArea, filteredRecords]);

  // Toggle basemap visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const applyVisibility = () => {
      if (map.getLayer("satellite-layer")) {
        map.setLayoutProperty(
          "satellite-layer",
          "visibility",
          basemap === "satellite" ? "visible" : "none"
        );
      }
      if (map.getLayer("onemap-layer")) {
        map.setLayoutProperty(
          "onemap-layer",
          "visibility",
          basemap === "onemap" ? "visible" : "none"
        );
      }
    };
    if (map.isStyleLoaded()) {
      applyVisibility();
    } else {
      map.once("load", applyVisibility);
    }
  }, [basemap]);

  // Highlight selected roof
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    if (map.getLayer("roofs-selected")) {
      map.setFilter("roofs-selected", [
        "==",
        ["get", "id"],
        selectedRoof?.id ?? "",
      ]);
    }
  }, [selectedRoof]);

  return <div ref={containerRef} className="w-full h-full" />;
}
