"use client";

import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import type { BasemapMode, RoofFeature } from "@/types/roof";

interface SolarMapProps {
  features: RoofFeature[];
  selectedRoof: RoofFeature | null;
  onSelectRoof: (roof: RoofFeature | null) => void;
  basemap: BasemapMode;
  activeSubzone: string;
}

// Centered over the Western Industrial Corridor (Tuas South -> Pioneer -> Jurong)
const CORRIDOR_CENTER: [number, number] = [103.666, 1.300];
const CORRIDOR_ZOOM = 12.6;

export function SolarMap({
  features,
  selectedRoof,
  onSelectRoof,
  basemap,
  activeSubzone,
}: SolarMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const featuresRef = useRef<RoofFeature[]>(features);
  featuresRef.current = features;
  const prevSubzoneRef = useRef<string>(activeSubzone);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      center: CORRIDOR_CENTER,
      zoom: CORRIDOR_ZOOM,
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
            tiles: ["https://www.onemap.gov.sg/maps/tiles/Default/{z}/{y}/{x}.png"],
            tileSize: 256,
            maxzoom: 19,
            attribution: "OneMap © contributors | Singapore Land Authority",
          },
          roofs: {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: featuresRef.current,
            },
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
            paint: {
              "fill-color": [
                "case",
                ["==", ["get", "has_solar"], true],
                "#10b981",
                "#f59e0b",
              ],
              "fill-opacity": 0.5,
            },
          },
          {
            id: "roofs-outline",
            type: "line",
            source: "roofs",
            paint: {
              "line-color": [
                "case",
                ["==", ["get", "has_solar"], true],
                "#34d399",
                "#fbbf24",
              ],
              "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.7, 16, 1.8],
            },
          },
          {
            id: "roofs-selected",
            type: "line",
            source: "roofs",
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
      const match = featuresRef.current.find((f) => f.properties.id === clickedId) ?? null;
      onSelectRoof(match);
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Update GeoJSON source when filters change
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const updateSource = () => {
      const src = map.getSource("roofs") as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData({
          type: "FeatureCollection",
          features,
        } as GeoJSON.FeatureCollection);
      }
    };
    if (map.isStyleLoaded()) {
      updateSource();
    } else {
      map.once("load", updateSource);
    }
  }, [features]);

  // Smoothly fit map bounds when user changes the industrial estate / subzone dropdown
  useEffect(() => {
    const map = mapRef.current;
    if (!map || prevSubzoneRef.current === activeSubzone) return;
    prevSubzoneRef.current = activeSubzone;

    if (activeSubzone === "all") {
      map.flyTo({ center: CORRIDOR_CENTER, zoom: CORRIDOR_ZOOM, duration: 900 });
      return;
    }
    if (features.length === 0) return;

    const bounds = new maplibregl.LngLatBounds();
    for (const f of features) {
      bounds.extend([f.properties.centroid_lon, f.properties.centroid_lat]);
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: 60, maxZoom: 15.5, duration: 900 });
    }
  }, [activeSubzone, features]);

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
        selectedRoof?.properties.id ?? "",
      ]);
    }
  }, [selectedRoof]);

  return <div ref={containerRef} className="w-full h-full" />;
}
