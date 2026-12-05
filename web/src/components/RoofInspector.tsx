"use client";

import { Building2, CheckCircle2, ExternalLink, MapPin, Sun, X } from "lucide-react";
import type { RoofFeature } from "@/types/roof";

interface RoofInspectorProps {
  roof: RoofFeature | null;
  onClose: () => void;
}

export function RoofInspector({ roof, onClose }: RoofInspectorProps) {
  if (!roof) return null;
  const p = roof.properties;

  const oneMapUrl = `https://www.onemap.gov.sg/?lat=${p.centroid_lat}&lng=${p.centroid_lon}`;

  return (
    <div className="absolute top-4 right-4 w-80 md:w-96 bg-slate-900/95 backdrop-blur border border-slate-700 rounded-xl shadow-2xl z-20 overflow-hidden">
      <div className="p-4 border-b border-slate-800 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 mb-1">
            {p.has_solar ? (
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
            <span className="text-[11px] text-slate-400">
              {Math.round(p.confidence * 100)}% conf.
            </span>
          </div>
          <h2 className="font-semibold text-sm text-white truncate">
            {p.building_name}
          </h2>
          <p className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
            <MapPin className="w-3 h-3 shrink-0" />
            <span className="truncate">
              {p.address}
              {p.postal_code ? ` (S${p.postal_code})` : ""}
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

      <div className="p-4 space-y-3 text-xs">
        <div className="flex items-center justify-between text-slate-300">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Building2 className="w-3.5 h-3.5" />
            Building Type
          </span>
          <span className="font-medium">{p.building_type}</span>
        </div>

        {p.source_dataset && (
          <div className="flex items-center justify-between text-slate-300">
            <span className="text-slate-400">Footprint Source</span>
            <span className="font-medium text-slate-200">{p.source_dataset}</span>
          </div>
        )}

        <div className="grid grid-cols-2 gap-2.5 pt-1">
          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">Roof Footprint</div>
            <div className="text-sm font-semibold text-white mt-0.5">
              {p.roof_area_m2.toLocaleString()} m²
            </div>
            <div className="text-[11px] text-slate-500">
              {p.usable_area_m2.toLocaleString()} m² usable
            </div>
          </div>

          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">Est. Capacity</div>
            <div className="text-sm font-semibold text-amber-400 mt-0.5">
              {p.potential_kwp.toLocaleString()} kWp
            </div>
            <div className="text-[11px] text-slate-500">
              {p.annual_kwh.toLocaleString()} kWh/yr
            </div>
          </div>

          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">Est. Bill Savings</div>
            <div className="text-sm font-semibold text-emerald-400 mt-0.5">
              S${p.annual_savings_sgd.toLocaleString()}/yr
            </div>
          </div>

          <div className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
            <div className="text-[11px] text-slate-400">CO₂ Offset</div>
            <div className="text-sm font-semibold text-sky-400 mt-0.5">
              {p.annual_co2_tons.toLocaleString()} t/yr
            </div>
          </div>
        </div>

        <div className="pt-2 border-t border-slate-800 flex items-center justify-between text-[11px] text-slate-500">
          <span>Detector: {p.detection_method}</span>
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
