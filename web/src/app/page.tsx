"use client";

import { useEffect, useMemo, useState } from "react";
import { FilterSidebar } from "@/components/FilterSidebar";
import { RoofInspector } from "@/components/RoofInspector";
import { SolarMap } from "@/components/SolarMap";
import { hydrateIndexPayload, matchesRoofFilters } from "@/lib/filterRoofs";
import type {
  BasemapMode,
  MainlandIndexPayload,
  MainlandMetadata,
  RoofFilterState,
  RoofRecord,
} from "@/types/roof";

export default function HomePage() {
  const [records, setRecords] = useState<RoofRecord[]>([]);
  const [metadata, setMetadata] = useState<MainlandMetadata | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [basemap, setBasemap] = useState<BasemapMode>("satellite");
  const [selectedRoof, setSelectedRoof] = useState<RoofRecord | null>(null);
  const [filters, setFilters] = useState<RoofFilterState>({
    search: "",
    hdbMode: "all",
    solarStatus: "all",
    region: "all",
    planningArea: "all",
    buildingType: "all",
    minAreaM2: 50,
    minConfidence: 0.25,
  });

  useEffect(() => {
    fetch("/data/sg_mainland_index.json")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((payload: MainlandIndexPayload) => {
        setMetadata(payload.metadata);
        setRecords(hydrateIndexPayload(payload));
        setLoading(false);
      })
      .catch((err) => {
        setError(`Failed to load Mainland Singapore index: ${err.message}`);
        setLoading(false);
      });
  }, []);

  const recordsById = useMemo(() => {
    const map = new Map<string, RoofRecord>();
    for (const r of records) {
      map.set(r.id, r);
    }
    return map;
  }, [records]);

  const regions = useMemo(() => {
    const set = new Set<string>();
    for (const r of records) {
      if (r.region) set.add(r.region);
    }
    return Array.from(set).sort();
  }, [records]);

  const planningAreas = useMemo(() => {
    const set = new Set<string>();
    for (const r of records) {
      if (filters.region !== "all" && r.region !== filters.region) continue;
      if (r.planning_area) set.add(r.planning_area);
    }
    return Array.from(set).sort();
  }, [records, filters.region]);

  const buildingTypes = useMemo(() => {
    const set = new Set<string>();
    for (const r of records) {
      if (r.building_type) set.add(r.building_type);
    }
    return Array.from(set).sort();
  }, [records]);

  const filteredRecords = useMemo(() => {
    const q = filters.search.trim().toLowerCase();
    return records.filter((r) => matchesRoofFilters(r, filters, q));
  }, [records, filters]);

  return (
    <main className="flex h-screen w-screen overflow-hidden bg-slate-950">
      <FilterSidebar
        filters={filters}
        onFiltersChange={setFilters}
        basemap={basemap}
        onBasemapChange={setBasemap}
        filteredRecords={filteredRecords}
        totalCount={records.length}
        regions={regions}
        planningAreas={planningAreas}
        buildingTypes={buildingTypes}
        pilotName={metadata?.pilot_name ?? "Mainland Singapore (All 5 Regions)"}
      />

      <div className="relative flex-1 h-full">
        {error && (
          <div className="absolute top-4 left-4 z-30 bg-red-950/90 border border-red-700 text-red-200 px-4 py-2.5 rounded-lg text-xs">
            {error}
          </div>
        )}
        {loading && !error && (
          <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/70 text-sm text-slate-300">
            Loading Mainland Singapore rooftop solar index...
          </div>
        )}
        <SolarMap
          recordsById={recordsById}
          filteredRecords={filteredRecords}
          filters={filters}
          selectedRoof={selectedRoof}
          onSelectRoof={setSelectedRoof}
          basemap={basemap}
        />
        <RoofInspector roof={selectedRoof} onClose={() => setSelectedRoof(null)} />
      </div>
    </main>
  );
}
