export interface RoofProperties {
  id: string;
  osm_id?: number;
  source_dataset?: string;
  source_record_id?: string;
  building_name: string;
  address: string;
  postal_code: string;
  subzone?: string;
  building_type: string;
  height_m?: number | null;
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

export type RoofGeometry =
  | {
      type: "Polygon";
      coordinates: number[][][];
    }
  | {
      type: "MultiPolygon";
      coordinates: number[][][][];
    };

export interface RoofFeature {
  type: "Feature";
  geometry: RoofGeometry;
  properties: RoofProperties;
}

export interface RoofFeatureCollection {
  type: "FeatureCollection";
  metadata?: {
    pilot_name: string;
    footprint_source?: string;
    bbox: number[];
    generated_at: string;
    total_buildings: number;
    solar_installed_count: number;
    unpaneled_leads_count: number;
    total_lead_potential_mwp?: number;
  };
  features: RoofFeature[];
}

export type SolarStatusFilter = "all" | "no_solar" | "has_solar";
export type BasemapMode = "satellite" | "onemap";

export interface RoofFilterState {
  search: string;
  solarStatus: SolarStatusFilter;
  subzone: string;
  buildingType: string;
  minAreaM2: number;
  minConfidence: number;
}
