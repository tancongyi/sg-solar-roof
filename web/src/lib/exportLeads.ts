import type { RoofFilterState, RoofRecord } from "@/types/roof";

function escapeCsvCell(value: string | number | boolean | null | undefined): string {
  const str = String(value ?? "");
  if (str.includes(",") || str.includes('"') || str.includes("\n")) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function exportRoofsToCsv(records: RoofRecord[], filename = "sg-solar-leads.csv"): void {
  const headers = [
    "id",
    "building_name",
    "address",
    "postal_code",
    "region",
    "planning_area",
    "building_type",
    "is_hdb",
    "source_dataset",
    "has_solar",
    "confidence",
    "solar_coverage_ratio",
    "roof_area_m2",
    "usable_area_m2",
    "potential_kwp",
    "annual_kwh",
    "annual_savings_sgd",
    "annual_co2_tons",
    "centroid_lat",
    "centroid_lon",
  ];

  const chunks: string[] = [headers.join(",") + "\n"];
  for (const p of records) {
    const row = [
      p.id,
      p.building_name,
      p.address,
      p.postal_code,
      p.region,
      p.planning_area,
      p.building_type,
      p.is_hdb,
      p.source_dataset,
      p.has_solar,
      p.confidence,
      p.solar_coverage_ratio,
      p.roof_area_m2,
      p.usable_area_m2,
      p.potential_kwp,
      p.annual_kwh,
      p.annual_savings_sgd,
      p.annual_co2_tons,
      p.centroid_lat,
      p.centroid_lon,
    ]
      .map(escapeCsvCell)
      .join(",");
    chunks.push(row + "\n");
  }

  const blob = new Blob(chunks, { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export async function exportRoofsToGeoJsonViaApi(
  filters: RoofFilterState,
  filename = "sg-solar-leads.geojson"
): Promise<void> {
  const res = await fetch("/api/export-geojson", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filters }),
  });
  if (!res.ok) {
    throw new Error(`GeoJSON export failed (HTTP ${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
