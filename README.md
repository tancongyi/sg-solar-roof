# Singapore Solar Roofs Lead-Gen Platform

Interactive lead-generation platform for commercial and industrial solar installers in Singapore, covering the **Western Industrial Corridor (Tuas – Pioneer – Jurong)** pilot.

## Architecture

1. **`pipeline/` (Python 3.12+)**:
   - Fetches building footprints from OpenStreetMap (Overpass API) / Overture for the Western Industrial Corridor bounding box (`1.2550, 103.6050` to `1.3340, 103.7260`).
   - Fetches aerial/satellite tile imagery (Esri World Imagery by default, or configurable Mapbox / Google / custom XYZ via `IMAGERY_TILE_URL`).
   - Runs automated solar panel detection on each roof crop (pluggable CV/ML detector with a fast spectral/texture heuristic baseline).
   - Enriches buildings with **OneMap** Search / Reverse-Geocode API (address, building name, postal code).
   - Computes roof footprint area (m²), usable roof area (m²), estimated capacity (kWp), annual yield (kWh/yr), and CO₂ offset using Singapore irradiance constants.
   - Outputs precomputed GeoJSON (`web/public/data/western_corridor_roofs.geojson`) for zero-ops frontend serving.

2. **`web/` (Next.js + MapLibre GL JS)**:
   - Interactive map with **OneMap** basemap + **Esri World Imagery** satellite toggle.
   - Color-coded building footprints (`has_solar` vs. `no_solar` / high-potential leads).
   - Lead-gen filters: solar status, subzone, minimum roof area / kWp, confidence threshold, building type, and address/postal code search.
   - Roof inspector panel + **CSV / GeoJSON** lead export.

## Prerequisites

- **Node.js 20+ & npm** (to run `web/` locally — precomputed GeoJSON data is included so the web app works out of the box)
- **Python 3.12+** (optional — only needed to re-run or customize the `pipeline/`)

## Quick Start

### 1. Run the Next.js Webapp (Out of the Box)
```powershell
cd web
npm install
npm run dev
```
Open `http://localhost:3000` to explore the precomputed Western Industrial Corridor dataset (`web/public/data/western_corridor_roofs.geojson`, with `tuas_pilot_roofs.geojson` as fallback).

### 2. Re-run the Python Data & ML Pipeline (Optional)
Copy `pipeline/.env.example` to `pipeline/.env` (or export environment variables) if you want to configure optional settings such as `ONEMAP_API_TOKEN` or a custom `IMAGERY_TILE_URL`.

```powershell
cd pipeline
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run_pilot.py
```

#### Pipeline Environment Variables
| Variable | Default | Description |
| --- | --- | --- |
| `ONEMAP_API_TOKEN` | *(empty)* | Optional OneMap API token for authenticated reverse geocoding |
| `IMAGERY_TILE_URL` | Esri World Imagery | XYZ tile URL template (`{z}`, `{y}`, `{x}`) |
| `IMAGERY_ZOOM` | `18` | Tile zoom level (~0.60 m/px at z18) |
| `TILE_WORKERS` | `16` | Concurrent tile download workers |
| `ONEMAP_WORKERS` | `8` | Concurrent OneMap enrichment workers |

## Data Sources & Attribution

- **Building Footprints**: OpenStreetMap contributors (ODbL) / Overture Maps Foundation
- **Singapore Basemap & Geocoding**: OneMap (Singapore Land Authority)
- **Satellite Imagery**: Esri World Imagery (Maxar / Earthstar Geographics)

## License

MIT License — see [LICENSE](LICENSE) for details.
