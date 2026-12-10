# Singapore Solar Roofs

An interactive map of every rooftop in mainland Singapore, built to generate leads for solar installers. It shows which roofs already have solar panels, which don't, and how much solar each unused roof could take.

The pipeline finds existing panels in aerial imagery with a YOLOv8 segmentation model, estimates each roof's capacity, yearly output, savings and CO₂ offset, and packages everything for a fast, zero-backend web map.

**Latest run (5 Dec 2026):** 165,684 roofs ≥ 50 m² (including 11,970 HDB blocks) · 14,122 with solar detected · 151,562 unpaneled leads · ~7,485 MWp private-roof potential (~8,347 MWp including HDB).

> Potential figures are upper-bound screening estimates. They apply fixed usable-area ratios and don't account for shading, structural load or rooftop equipment. Use them to rank leads, not to quote system sizes.

## How it works

### 1. Data pipeline — `pipeline/` (Python 3.12+)

`run_pilot.py` runs six stages:

1. **Footprints:** loads Overture Maps buildings, regions, planning areas and land use for the mainland Singapore bounding box, keeps roofs ≥ 50 m², and drops offshore islands (Jurong Island, Sentosa, Tekong, Ubin, Southern Islands). HDB blocks are flagged by joining against the URA Master Plan 2019 building layer. Buildings are classified as commercial/industrial, landed residential or HDB.
2. **Addresses:** spatially joins Overture address points to add street address, building name and postal code.
3. **Imagery:** groups roofs into 512×512 "supertiles" and downloads aerial tiles (Esri World Imagery by default). Zoom adapts to roof size: z19 (~0.3 m/px) for roofs under 1,500 m², z18 (~0.6 m/px) for larger ones.
4. **Solar detection:** runs a pretrained YOLOv8s-seg solar-panel model ([finloop/yolov8s-seg-solar-panels](https://huggingface.co/finloop/yolov8s-seg-solar-panels)) in batches on the GPU (falls back to CPU), then intersects detected panels with roofs to set `has_solar`, `confidence` and `solar_coverage_ratio`. Progress is checkpointed, so interrupted runs resume.
5. **Outputs:** writes an enriched Parquet file and an NDJSON feature store to `pipeline/.cache/`, plus a compact tabular index for the web app.
6. **Vector tiles:** builds a Hilbert-clustered PMTiles archive of roof polygons.

#### Sizing assumptions (`pipeline/config.py`)

| Constant | Value |
| --- | --- |
| Usable roof ratio | 65% commercial/industrial · 45% landed · 40% HDB |
| Panel power density | 0.20 kWp/m² |
| Specific yield | 1,280 kWh/kWp/yr |
| Tariff (savings) | S$0.28/kWh |
| Grid emission factor | 0.4057 kg CO₂/kWh (EMA) |

### 2. Web app — `web/` (Next.js 15 + MapLibre GL + PMTiles)

- Satellite (Esri) and OneMap basemaps.
- Roof polygons streamed from `sg_mainland_roofs.pmtiles` and coloured by solar status.
- Filter sidebar: search by street, postal code or building; region; planning area; solar status; building type; HDB include/exclude/only; minimum roof area; minimum model confidence.
- Roof inspector panel with area, capacity, yield, savings and CO₂ for the selected roof.
- Lead export:
  - **CSV:** in the browser, from the filtered index.
  - **GeoJSON:** via `/api/export-geojson`, which streams from `pipeline/.cache/sg_mainland_roofs.ndjson`. This only works after you've run the pipeline locally.

## Repository layout

```
pipeline/
  run_pilot.py          # entry point: runs all six stages
  config.py             # paths, bbox, zoom, sizing constants
  fetch_footprints.py   # Overture buildings/divisions/land use + HDB join
  enrichment.py         # address join + solar potential calculation
  tiles.py              # supertile planning and imagery download/cache
  detector.py           # YOLOv8s-seg inference and roof assignment
  pmtiles_builder.py    # Parquet/NDJSON/index JSON/PMTiles outputs
  models/               # yolov8s_solar_seg.pt (auto-downloaded if missing)
web/
  asset/                # MasterPlan2019Buildinglayer.geojson (not in git)
  public/data/          # sg_mainland_roofs.pmtiles, sg_mainland_index.json
  src/app/              # page + export-geojson API route
  src/components/       # SolarMap, FilterSidebar, RoofInspector
  src/lib/              # filtering and export helpers
```

## Quick start

### Prerequisites

- **Node.js 20+** to run the web app.
- **Python 3.12+** only if you want to re-run the pipeline. An NVIDIA GPU with CUDA-enabled PyTorch is strongly recommended. The full mainland run works on CPU but is very slow.

### Run the web app

The app reads `web/public/data/sg_mainland_roofs.pmtiles` and `web/public/data/sg_mainland_index.json`. If those files are present, no pipeline run is needed.

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:3000.

### Re-run the pipeline

1. *(Optional, recommended)* Download the URA **Master Plan 2019 Building layer** GeoJSON from [data.gov.sg](https://data.gov.sg) and save it as `web/asset/MasterPlan2019Buildinglayer.geojson`. Without it, HDB blocks aren't flagged and get commercial/residential sizing instead.
2. Set up and run:

```powershell
cd pipeline
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run_pilot.py                      # full mainland run
python run_pilot.py --max-buildings 500  # quick smoke test on the 500 largest roofs
python run_pilot.py --no-cache           # re-download Overture data
```

Downloads (Overture tables, imagery tiles, YOLO checkpoints) are cached in `pipeline/.cache/`, so re-runs are much faster.

#### Environment variables

All are optional. Set them in your shell before running the pipeline (e.g. `$env:YOLO_BATCH_SIZE = "16"` in PowerShell). `pipeline/.env.example` lists them with their defaults; the pipeline does not load a `.env` file automatically.

| Variable | Default | Description |
| --- | --- | --- |
| `IMAGERY_TILE_URL` | Esri World Imagery | XYZ tile template using `{z}`, `{y}`, `{x}` |
| `SMALL_ROOF_ZOOM` | `19` | Zoom for roofs below the area threshold |
| `LARGE_ROOF_ZOOM` | `18` | Zoom for roofs at or above the threshold |
| `ADAPTIVE_ZOOM_AREA_M2` | `1500` | Roof area (m²) where zoom switches |
| `TILE_WORKERS` | `24` | Concurrent tile downloads |
| `YOLO_BATCH_SIZE` | `32` | Inference batch size (lower it if you run out of GPU memory) |
| `YOLO_CONF_THRESHOLD` | `0.25` | Minimum detection confidence |

## Data sources & attribution

- **Building footprints, divisions, land use, addresses:** © Overture Maps Foundation (includes OpenStreetMap contributors, ODbL)
- **HDB building layer:** URA Master Plan 2019, via data.gov.sg (Singapore Open Data Licence)
- **Basemap:** OneMap © Singapore Land Authority
- **Satellite imagery:** Esri World Imagery (Esri, Maxar, Earthstar Geographics). Check Esri's terms before using it in bulk or commercially.
- **Solar segmentation model:** finloop/yolov8s-seg-solar-panels (Hugging Face), via Ultralytics YOLOv8

## License

MIT. See [LICENSE](LICENSE).
