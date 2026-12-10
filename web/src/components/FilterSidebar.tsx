"use client";

import { useState } from "react";
import { Download, FileJson, Loader2, Search, SlidersHorizontal, Sun, Zap } from "lucide-react";
import type { BasemapMode, HdbFilterMode, RoofFilterState, RoofRecord } from "@/types/roof";
import { exportRoofsToCsv, exportRoofsToGeoJsonViaApi } from "@/lib/exportLeads";

interface FilterSidebarProps {
  filters: RoofFilterState;
  onFiltersChange: (next: RoofFilterState) => void;
  basemap: BasemapMode;
  onBasemapChange: (mode: BasemapMode) => void;
  filteredRecords: RoofRecord[];
  totalCount: number;
  regions: string[];
  planningAreas: string[];
  buildingTypes: string[];
  pilotName: string;
}

export function FilterSidebar({
  filters,
  onFiltersChange,
  basemap,
  onBasemapChange,
  filteredRecords,
  totalCount,
  regions,
  planningAreas,
  buildingTypes,
  pilotName,
}: FilterSidebarProps) {
  const [exportingGeoJson, setExportingGeoJson] = useState(false);

  const unpaneled = filteredRecords.filter((r) => !r.has_solar);
  const totalLeadKwp = unpaneled.reduce((acc, r) => acc + r.potential_kwp, 0);
  const totalLeadGwh = unpaneled.reduce((acc, r) => acc + r.annual_kwh, 0) / 1_000_000;

  const handleGeoJsonExport = async () => {
    try {
      setExportingGeoJson(true);
      await exportRoofsToGeoJsonViaApi(filters);
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to export GeoJSON");
    } finally {
      setExportingGeoJson(false);
    }
  };

  const setHdbMode = (mode: HdbFilterMode) => {
    onFiltersChange({ ...filters, hdbMode: mode });
  };

  return (
    <aside className="w-80 md:w-96 h-full bg-slate-900/95 border-r border-slate-800 flex flex-col z-10 overflow-y-auto">
      <div className="p-4 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-lg bg-amber-500/15 text-amber-400">
            <Sun className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h1 className="font-semibold text-base text-white tracking-tight">
              SG Solar Roofs
            </h1>
            <p className="text-xs text-slate-400 truncate" title={pilotName}>
              {pilotName}
            </p>
          </div>
        </div>
      </div>

      {/* KPI Summary */}
      <div className="p-4 grid grid-cols-2 gap-2.5 border-b border-slate-800">
        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Un-paneled Leads
          </div>
          <div className="text-xl font-bold text-amber-400 mt-0.5">
            {unpaneled.length.toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-500">
            of {filteredRecords.length.toLocaleString()} shown ({totalCount.toLocaleString()} total)
          </div>
        </div>
        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Lead Potential
          </div>
          <div className="text-xl font-bold text-emerald-400 mt-0.5">
            {(totalLeadKwp / 1000).toFixed(1)}
            <span className="text-xs font-normal text-slate-400 ml-1">MWp</span>
          </div>
          <div className="text-[11px] text-slate-500">
            {totalLeadGwh.toFixed(1)} GWh/yr
          </div>
        </div>
      </div>

      {/* Basemap Switcher */}
      <div className="p-4 border-b border-slate-800 space-y-2">
        <label className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
          <Zap className="w-3.5 h-3.5 text-slate-400" />
          Basemap Layer
        </label>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => onBasemapChange("satellite")}
            className={`px-3 py-1.5 rounded-md text-xs font-medium border transition ${
              basemap === "satellite"
                ? "bg-amber-500/20 border-amber-500 text-amber-300"
                : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200"
            }`}
          >
            Aerial Satellite
          </button>
          <button
            type="button"
            onClick={() => onBasemapChange("onemap")}
            className={`px-3 py-1.5 rounded-md text-xs font-medium border transition ${
              basemap === "onemap"
                ? "bg-sky-500/20 border-sky-500 text-sky-300"
                : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200"
            }`}
          >
            OneMap SG
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="p-4 space-y-3.5 flex-1">
        <div className="flex items-center justify-between text-xs font-medium text-slate-300">
          <span className="flex items-center gap-1.5">
            <SlidersHorizontal className="w-3.5 h-3.5 text-slate-400" />
            Lead Filters
          </span>
        </div>

        {/* HDB / SolarNova Toggle */}
        <div className="space-y-1.5">
          <label className="text-xs text-slate-400">HDB Public Housing (SolarNova)</label>
          <div className="grid grid-cols-3 gap-1.5">
            <button
              type="button"
              onClick={() => setHdbMode("all")}
              className={`px-2 py-1.5 rounded-md text-[11px] font-medium border transition ${
                filters.hdbMode === "all"
                  ? "bg-amber-500/20 border-amber-500 text-amber-300"
                  : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              All Roofs
            </button>
            <button
              type="button"
              onClick={() => setHdbMode("exclude_hdb")}
              className={`px-2 py-1.5 rounded-md text-[11px] font-medium border transition ${
                filters.hdbMode === "exclude_hdb"
                  ? "bg-amber-500/20 border-amber-500 text-amber-300"
                  : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              No HDB (Private)
            </button>
            <button
              type="button"
              onClick={() => setHdbMode("hdb_only")}
              className={`px-2 py-1.5 rounded-md text-[11px] font-medium border transition ${
                filters.hdbMode === "hdb_only"
                  ? "bg-sky-500/20 border-sky-500 text-sky-300"
                  : "bg-slate-950 border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              HDB Only
            </button>
          </div>
        </div>

        {/* Search */}
        <div className="relative">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            type="text"
            value={filters.search}
            onChange={(e) => onFiltersChange({ ...filters, search: e.target.value })}
            placeholder="Search street, postal code, building..."
            className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-9 pr-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-amber-500"
          />
        </div>

        {/* Region */}
        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <label className="text-xs text-slate-400">Region</label>
            <select
              value={filters.region}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  region: e.target.value,
                  planningArea: "all",
                })
              }
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-amber-500"
            >
              <option value="all">All 5 Regions</option>
              {regions.map((reg) => (
                <option key={reg} value={reg}>
                  {reg.replace(" Region", "")}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs text-slate-400">Planning Area</label>
            <select
              value={filters.planningArea}
              onChange={(e) =>
                onFiltersChange({ ...filters, planningArea: e.target.value })
              }
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-amber-500"
            >
              <option value="all">All Areas ({planningAreas.length})</option>
              {planningAreas.map((pa) => (
                <option key={pa} value={pa}>
                  {pa}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Solar Status & Building Type */}
        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <label className="text-xs text-slate-400">Solar Status</label>
            <select
              value={filters.solarStatus}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  solarStatus: e.target.value as RoofFilterState["solarStatus"],
                })
              }
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-amber-500"
            >
              <option value="all">All Statuses</option>
              <option value="no_solar">Un-paneled Leads</option>
              <option value="has_solar">Solar Installed</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs text-slate-400">Building Type</label>
            <select
              value={filters.buildingType}
              onChange={(e) =>
                onFiltersChange({ ...filters, buildingType: e.target.value })
              }
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-amber-500"
            >
              <option value="all">All Categories</option>
              {buildingTypes.map((bt) => (
                <option key={bt} value={bt}>
                  {bt}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Min Roof Area */}
        <div className="space-y-1">
          <div className="flex justify-between text-xs">
            <span className="text-slate-400">Min Roof Area</span>
            <span className="text-slate-200 font-medium">
              {filters.minAreaM2.toLocaleString()} m²
            </span>
          </div>
          <input
            type="range"
            min={50}
            max={15000}
            step={50}
            value={filters.minAreaM2}
            onChange={(e) =>
              onFiltersChange({ ...filters, minAreaM2: Number(e.target.value) })
            }
            className="w-full accent-amber-500"
          />
        </div>

        {/* Min Confidence */}
        <div className="space-y-1">
          <div className="flex justify-between text-xs">
            <span className="text-slate-400">Min Model Confidence</span>
            <span className="text-slate-200 font-medium">
              {Math.round(filters.minConfidence * 100)}%
            </span>
          </div>
          <input
            type="range"
            min={0.25}
            max={0.95}
            step={0.05}
            value={filters.minConfidence}
            onChange={(e) =>
              onFiltersChange({ ...filters, minConfidence: Number(e.target.value) })
            }
            className="w-full accent-amber-500"
          />
        </div>

        {/* Legend */}
        <div className="pt-2 border-t border-slate-800 space-y-1.5 text-xs">
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-sm bg-amber-500 inline-block" />
            <span className="text-slate-300">Un-paneled Private Lead</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-sm bg-sky-400 inline-block" />
            <span className="text-slate-300">Un-paneled HDB Block (SolarNova)</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-sm bg-emerald-500 inline-block" />
            <span className="text-slate-300">Solar Panels Detected</span>
          </div>
        </div>
      </div>

      {/* Export Actions */}
      <div className="p-4 border-t border-slate-800 bg-slate-950/60 space-y-2">
        <div className="text-[11px] text-slate-400">
          Exporting {filteredRecords.length.toLocaleString()} matching roof
          {filteredRecords.length === 1 ? "" : "s"}
        </div>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={filteredRecords.length === 0}
            onClick={() => exportRoofsToCsv(filteredRecords)}
            className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 font-semibold text-xs transition"
          >
            <Download className="w-3.5 h-3.5" />
            CSV Leads
          </button>
          <button
            type="button"
            disabled={filteredRecords.length === 0 || exportingGeoJson}
            onClick={handleGeoJsonExport}
            className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-100 font-medium text-xs transition"
          >
            {exportingGeoJson ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FileJson className="w-3.5 h-3.5" />
            )}
            GeoJSON
          </button>
        </div>
      </div>
    </aside>
  );
}
