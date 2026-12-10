export interface RoofRecord {
  id: string;
  building_name: string;
  address: string;
  postal_code: string;
  region: string;
  planning_area: string;
  building_type: string;
  is_hdb: boolean;
  source_dataset: string;
  height_m: number | null;
  centroid_lat: number;
  centroid_lon: number;
  roof_area_m2: number;
  has_solar: boolean;
  confidence: number;
  solar_coverage_ratio: number;
  detection_method: string;
  usable_area_m2: number;
  potential_kwp: number;
  annual_kwh: number;
  annual_savings_sgd: number;
  annual_co2_tons: number;
}

export interface MainlandMetadata {
  pilot_name: string;
  footprint_source: string;
  detector: string;
  bbox: number[];
  generated_at: string;
  total_buildings: number;
  solar_installed_count: number;
  unpaneled_leads_count: number;
  hdb_count: number;
  private_lead_potential_mwp: number;
  total_lead_potential_mwp: number;
}

export interface MainlandIndexPayload {
  metadata: MainlandMetadata;
  columns: string[];
  rows: unknown[][];
}

export type SolarStatusFilter = "all" | "no_solar" | "has_solar";
export type HdbFilterMode = "all" | "exclude_hdb" | "hdb_only";
export type BasemapMode = "satellite" | "onemap";

export interface RoofFilterState {
  search: string;
  hdbMode: HdbFilterMode;
  solarStatus: SolarStatusFilter;
  region: string;
  planningArea: string;
  buildingType: string;
  minAreaM2: number;
  minConfidence: number;
}
