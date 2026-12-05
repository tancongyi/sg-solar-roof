import type { RoofFeature } from "@/types/roof";

function escapeCsvCell(value: string | number | boolean): string {
  const str = String(value ?? "");
  if (str.includes(",") || str.includes('"') || str.includes("\n")) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function triggerDownload(content: string, filename: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export function exportRoofsToCsv(features: RoofFeature[], filename = "sg-solar-leads.csv"): void {
  const headers = [
    "id",
    "building_name",
    "address",
    "postal_code",
    "subzone",
    "building_type",
    "source_dataset",
    "has_solar",
    "confidence",
    "roof_area_m2",
    "usable_area_m2",
    "potential_kwp",
    "annual_kwh",
    "annual_savings_sgd",
    "annual_co2_tons",
    "centroid_lat",
    "centroid_lon",
  ];

  const rows = features.map((f) => {
    const p = f.properties;
    return [
      p.id,
      p.building_name,
      p.address,
      p.postal_code,
      p.subzone ?? "",
      p.building_type,
      p.source_dataset ?? "",
      p.has_solar,
      p.confidence,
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
  });

  const csv = [headers.join(","), ...rows].join("\n");
  triggerDownload(csv, filename, "text/csv;charset=utf-8;");
}

export function exportRoofsToGeoJson(
  features: RoofFeature[],
  filename = "sg-solar-leads.geojson"
): void {
  const collection = {
    type: "FeatureCollection",
    features,
  };
  triggerDownload(JSON.stringify(collection, null, 2), filename, "application/geo+json");
}
