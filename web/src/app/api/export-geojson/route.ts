import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { NextResponse } from "next/server";
import { matchesRoofFilters } from "@/lib/filterRoofs";
import type { RoofFilterState } from "@/types/roof";

export const runtime = "nodejs";

export async function POST(request: Request) {
  const body = (await request.json()) as { filters: RoofFilterState };
  const filters = body.filters;

  const ndjsonPath = path.resolve(
    process.cwd(),
    "..",
    "pipeline",
    ".cache",
    "sg_mainland_roofs.ndjson"
  );

  if (!fs.existsSync(ndjsonPath)) {
    return NextResponse.json(
      { error: "NDJSON feature store not found. Run pipeline/run_pilot.py first." },
      { status: 404 }
    );
  }

  const normalizedQuery = (filters.search ?? "").trim().toLowerCase();
  const encoder = new TextEncoder();

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      controller.enqueue(encoder.encode('{"type":"FeatureCollection","features":[\n'));
      const fileStream = fs.createReadStream(ndjsonPath, { encoding: "utf-8" });
      const rl = readline.createInterface({ input: fileStream, crlfDelay: Infinity });

      let first = true;
      try {
        for await (const line of rl) {
          if (!line) continue;
          const feat = JSON.parse(line);
          if (matchesRoofFilters(feat.properties, filters, normalizedQuery)) {
            const prefix = first ? "" : ",\n";
            controller.enqueue(encoder.encode(prefix + line));
            first = false;
          }
        }
        controller.enqueue(encoder.encode("\n]}\n"));
        controller.close();
      } catch (err) {
        controller.error(err);
      }
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "application/geo+json; charset=utf-8",
      "Content-Disposition": 'attachment; filename="sg-solar-leads.geojson"',
    },
  });
}
