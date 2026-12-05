"""Configuration and Singapore solar sizing constants for the pipeline."""

from pathlib import Path
import os

ROOT_DIR = Path(__file__).resolve().parent.parent
PIPELINE_DIR = Path(__file__).resolve().parent
CACHE_DIR = PIPELINE_DIR / ".cache"
TILE_CACHE_DIR = CACHE_DIR / "tiles"
ONEMAP_CACHE_PATH = CACHE_DIR / "onemap_geocode.json"

OUTPUT_GEOJSON_PATH = ROOT_DIR / "web" / "public" / "data" / "western_corridor_roofs.geojson"

# Western Industrial Corridor Bounding Box (south, west, north, east)
# Covers Tuas South, Tuas, Gul, Pioneer, Joo Koon, Boon Lay, Tukang, and Jurong Industrial / Penjuru
PILOT_BBOX = (1.2550, 103.6050, 1.3340, 103.7260)
PILOT_NAME = "Western Industrial Corridor (Tuas – Pioneer – Jurong)"

# Imagery configuration (Esri World Imagery default; override via env var for Mapbox/Google/SLA)
# Zoom 18 (~0.60 m/px) has complete, crisp Maxar coverage across Tuas South reclamation & Jurong
IMAGERY_TILE_URL = os.getenv(
    "IMAGERY_TILE_URL",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
)
IMAGERY_ZOOM = int(os.getenv("IMAGERY_ZOOM", "18"))
TILE_WORKERS = int(os.getenv("TILE_WORKERS", "16"))
ONEMAP_WORKERS = int(os.getenv("ONEMAP_WORKERS", "8"))

# OneMap API configuration
ONEMAP_API_TOKEN = os.getenv("ONEMAP_API_TOKEN", "")
ONEMAP_SEARCH_URL = "https://www.onemap.gov.sg/api/common/elastic/search"
ONEMAP_REVGEOCODE_URL = "https://www.onemap.gov.sg/api/public/revgeocode"

# Minimum roof footprint area (m^2) to include as a commercial/industrial lead
MIN_ROOF_AREA_M2 = 100.0

# Singapore Solar Potential Constants (Commercial/Industrial Flat Roofs)
USABLE_ROOF_RATIO = 0.65          # Accounts for HVAC, walkways, parapet setbacks
POWER_DENSITY_KWP_PER_M2 = 0.20   # ~200 Wp/m^2 modern monocrystalline panels
SPECIFIC_YIELD_KWH_PER_KWP = 1280 # Typical SG specific yield (kWh/kWp/year)
COMMERCIAL_TARIFF_SGD_PER_KWH = 0.28
CO2_KG_PER_KWH = 0.4057           # EMA grid emission factor
