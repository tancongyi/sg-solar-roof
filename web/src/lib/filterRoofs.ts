import type { MainlandIndexPayload, RoofFilterState, RoofRecord } from "@/types/roof";

export function hydrateIndexPayload(payload: MainlandIndexPayload): RoofRecord[] {
  const colIdx: Record<string, number> = {};
  payload.columns.forEach((col, i) => {
    colIdx[col] = i;
  });

  const iId = colIdx["id"];
  const iName = colIdx["building_name"];
  const iAddr = colIdx["address"];
  const iPostal = colIdx["postal_code"];
  const iRegion = colIdx["region"];
  const iPa = colIdx["planning_area"];
  const iType = colIdx["building_type"];
  const iHdb = colIdx["is_hdb"];
  const iSrc = colIdx["source_dataset"];
  const iHeight = colIdx["height_m"];
  const iLat = colIdx["centroid_lat"];
  const iLon = colIdx["centroid_lon"];
  const iArea = colIdx["roof_area_m2"];
  const iSolar = colIdx["has_solar"];
  const iConf = colIdx["confidence"];
  const iCov = colIdx["solar_coverage_ratio"];
  const iMethod = colIdx["detection_method"];
  const iUsable = colIdx["usable_area_m2"];
  const iKwp = colIdx["potential_kwp"];
  const iKwh = colIdx["annual_kwh"];
  const iSgd = colIdx["annual_savings_sgd"];
  const iCo2 = colIdx["annual_co2_tons"];

  return payload.rows.map((r) => ({
    id: String(r[iId]),
    building_name: String(r[iName] ?? ""),
    address: String(r[iAddr] ?? ""),
    postal_code: String(r[iPostal] ?? ""),
    region: String(r[iRegion] ?? ""),
    planning_area: String(r[iPa] ?? ""),
    building_type: String(r[iType] ?? ""),
    is_hdb: Boolean(r[iHdb]),
    source_dataset: String(r[iSrc] ?? ""),
    height_m: r[iHeight] != null ? Number(r[iHeight]) : null,
    centroid_lat: Number(r[iLat]),
    centroid_lon: Number(r[iLon]),
    roof_area_m2: Number(r[iArea]),
    has_solar: Boolean(r[iSolar]),
    confidence: Number(r[iConf]),
    solar_coverage_ratio: Number(r[iCov]),
    detection_method: String(r[iMethod] ?? ""),
    usable_area_m2: Number(r[iUsable]),
    potential_kwp: Number(r[iKwp]),
    annual_kwh: Number(r[iKwh]),
    annual_savings_sgd: Number(r[iSgd]),
    annual_co2_tons: Number(r[iCo2]),
  }));
}

export function matchesRoofFilters(
  p: Pick<
    RoofRecord,
    | "is_hdb"
    | "has_solar"
    | "region"
    | "planning_area"
    | "building_type"
    | "roof_area_m2"
    | "confidence"
    | "building_name"
    | "address"
    | "postal_code"
  >,
  filters: RoofFilterState,
  normalizedQuery?: string
): boolean {
  if (filters.hdbMode === "exclude_hdb" && p.is_hdb) return false;
  if (filters.hdbMode === "hdb_only" && !p.is_hdb) return false;
  if (filters.solarStatus === "no_solar" && p.has_solar) return false;
  if (filters.solarStatus === "has_solar" && !p.has_solar) return false;
  if (filters.region !== "all" && p.region !== filters.region) return false;
  if (filters.planningArea !== "all" && p.planning_area !== filters.planningArea) return false;
  if (filters.buildingType !== "all" && p.building_type !== filters.buildingType) return false;
  if (p.roof_area_m2 < filters.minAreaM2) return false;
  if (p.confidence < filters.minConfidence) return false;

  const q = normalizedQuery ?? filters.search.trim().toLowerCase();
  if (q) {
    const hay = `${p.building_name} ${p.address} ${p.postal_code} ${p.planning_area} ${p.building_type}`.toLowerCase();
    if (!hay.includes(q)) return false;
  }
  return true;
}
