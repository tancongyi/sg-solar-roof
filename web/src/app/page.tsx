"use client";

import { useEffect, useMemo, useState } from "react";
import { FilterSidebar } from "@/components/FilterSidebar";
import { RoofInspector } from "@/components/RoofInspector";
import { SolarMap } from "@/components/SolarMap";
import type {
  BasemapMode,
  RoofFeature,
  RoofFeatureCollection,
  RoofFilterState,
} from "@/types/roof";

export default function HomePage() {
  const [data, setData] = useState<RoofFeatureCollection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [basemap, setBasemap] = useState<BasemapMode>("satellite");
  const [selectedRoof, setSelectedRoof] = useState<RoofFeature | null>(null);
  const [filters, setFilters] = useState<RoofFilterState>({
    search: "",
    solarStatus: "all",
    subzone: "all",
    buildingType: "all",
    minAreaM2: 100,
    minConfidence: 0.5,
  });

  useEffect(() => {
    fetch("/data/western_corridor_roofs.geojson")
      .then((res) => {
        if (!res.ok) {
          return fetch("/data/tuas_pilot_roofs.geojson").then((fallback) => {
            if (!fallback.ok) throw new Error(`HTTP ${res.status}`);
            return fallback.json();
          });
        }
        return res.json();
      })
      .then((json: RoofFeatureCollection) => setData(json))
      .catch((err) => setError(`Failed to load roof dataset: ${err.message}`));
  }, []);

  const allFeatures = useMemo(() => data?.features ?? [], [data]);

  const subzones = useMemo(() => {
    const set = new Set<string>();
    for (const f of allFeatures) {
      if (f.properties.subzone) set.add(f.properties.subzone);
    }
    return Array.from(set).sort();
  }, [allFeatures]);

  const buildingTypes = useMemo(() => {
    const set = new Set(allFeatures.map((f) => f.properties.building_type));
    return Array.from(set).sort();
  }, [allFeatures]);

  const filteredFeatures = useMemo(() => {
    const q = filters.search.trim().toLowerCase();
    return allFeatures.filter((f) => {
      const p = f.properties;
      if (filters.solarStatus === "no_solar" && p.has_solar) return false;
      if (filters.solarStatus === "has_solar" && !p.has_solar) return false;
      if (filters.subzone !== "all" && p.subzone !== filters.subzone) return false;
      if (filters.buildingType !== "all" && p.building_type !== filters.buildingType) {
        return false;
      }
      if (p.roof_area_m2 < filters.minAreaM2) return false;
      if (p.confidence < filters.minConfidence) return false;
      if (q) {
        const hay = `${p.building_name} ${p.address} ${p.postal_code} ${p.subzone ?? ""} ${p.building_type}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [allFeatures, filters]);

  return (
    <main className="flex h-screen w-screen overflow-hidden bg-slate-950">
      <FilterSidebar
        filters={filters}
        onFiltersChange={setFilters}
        basemap={basemap}
        onBasemapChange={setBasemap}
        filteredFeatures={filteredFeatures}
        totalCount={allFeatures.length}
        subzones={subzones}
        buildingTypes={buildingTypes}
        pilotName={data?.metadata?.pilot_name ?? "Western Industrial Corridor"}
      />

      <div className="relative flex-1 h-full">
        {error && (
          <div className="absolute top-4 left-4 z-30 bg-red-950/90 border border-red-700 text-red-200 px-4 py-2.5 rounded-lg text-xs">
            {error}
          </div>
        )}
        {!data && !error && (
          <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/70 text-sm text-slate-300">
            Loading Western Industrial Corridor roof dataset...
          </div>
        )}
        <SolarMap
          features={filteredFeatures}
          selectedRoof={selectedRoof}
          onSelectRoof={setSelectedRoof}
          basemap={basemap}
          activeSubzone={filters.subzone}
        />
        <RoofInspector roof={selectedRoof} onClose={() => setSelectedRoof(null)} />
      </div>
    </main>
  );
}
