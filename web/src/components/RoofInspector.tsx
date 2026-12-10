"use client";

import { Building2, CheckCircle2, ExternalLink, MapPin, Sun, X } from "lucide-react";
import type { RoofRecord } from "@/types/roof";

interface RoofInspectorProps {
  roof: RoofRecord | null;
  onClose: () => void;
}

export function RoofInspector({ roof, onClose }: RoofInspectorProps) {
  if (!roof) return null;

  const oneMapUrl = `https://www.onemap.gov.sg/?lat=${roof.centroid_lat}&lng=${roof.centroid_lon}`;

  return (
    <div className="absolute top-4 right-4 w-80 md:w-96 bg-slate-900/95 backdrop-blur border border-slate-700 rounded-xl shadow-2xl z-20 overflow-hidden">
      <div className="p-4 border-b border-slate-800 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center flex-wrap gap-1.5 mb-1">
            {roof.has_solar ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                <CheckCircle2 className="w-3 h-3" />
                Solar Installed
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-500/20 text-amber-300 border border-amber-500/30">
                <Sun className="w-3 h-3" />
                Un-paneled Lead
              </span>
            )}
            {roof.is_hdb && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-sky-500/20 text-sky-300 border border-sky-500/30">
                HDB
              </span>
            )}
            <span className="text-[11px] text-slate-400">
              {Math.round(roof.confidence * 100)}% conf.
            </span>
          </div>
          <h2 className="font-semibold text-sm text-white truncate" title={roof.building_name}>
            {roof.building_name}
          </h2>
          <p className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
            <MapPin className="w-3 h-3 shrink-0" />
            <span className="truncate">
              {roof.address}
              {roof.postal_code ? ` (S${roof.postal_code})` : ""}
            </span>
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800"
          aria-label="Close roof inspector"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="p-4 space-y-2.5 text-xs">
        <div className="flex items-center justify-between text-slate-300">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Building2 className="w-3.5 h-3.5" />
            Category
          </span>
          <span className="font-medium">{roof.building_type}</span>
        </div>

        <div className="flex items-center justify-between text-slate-300">
          <span className="text-slate-400">Planning Area</span>
          <span className="font-medium">
            {roof.planning_area} ({roof.region.replace(" Region", "")})
          </span>
        </div>

        {roof.source_dataset && (
          <div className="flex items-center justify-between text-slate-300">
            <span className="text-slate-400">Footprint Source</span>
            <span className="font-medium text-slate-200">{roof.source_dataset}</span>
          </div>
        )}

        <div className="grid grid-cols-2 gap-2.5 pt-1">
          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">Roof Footprint</div>
            <div className="text-sm font-semibold text-white mt-0.5">
              {roof.roof_area_m2.toLocaleString()} m²
            </div>
            <div className="text-[11px] text-slate-500">
              {roof.usable_area_m2.toLocaleString()} m² usable
            </div>
          </div>

          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">Est. Capacity</div>
            <div className="text-sm font-semibold text-amber-400 mt-0.5">
              {roof.potential_kwp.toLocaleString()} kWp
            </div>
            <div className="text-[11px] text-slate-500">
              {roof.annual_kwh.toLocaleString()} kWh/yr
            </div>
          </div>

          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">Est. Bill Savings</div>
            <div className="text-sm font-semibold text-emerald-400 mt-0.5">
              S${roof.annual_savings_sgd.toLocaleString()}/yr
            </div>
          </div>

          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">CO₂ Offset</div>
            <div className="text-sm font-semibold text-sky-400 mt-0.5">
              {roof.annual_co2_tons.toLocaleString()} t/yr
            </div>
          </div>
        </div>

        <div className="pt-2 border-t border-slate-800 flex items-center justify-between text-[11px] text-slate-500">
          <span>
            {roof.detection_method}
            {roof.has_solar && roof.solar_coverage_ratio > 0
              ? ` (${Math.round(roof.solar_coverage_ratio * 100)}% roof PV)`
              : ""}
          </span>
          <a
            href={oneMapUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300 font-medium"
          >
            Open in OneMap
            <ExternalLink className="w-3 h-3" />
          </a>
        </div>
      </div>
    </div>
  );
}
