"""Configuration and Singapore solar sizing constants for Mainland Singapore."""

from pathlib import Path
import os

ROOT_DIR = Path(__file__).resolve().parent.parent
PIPELINE_DIR = Path(__file__).resolve().parent
CACHE_DIR = PIPELINE_DIR / ".cache"
TILE_CACHE_DIR = CACHE_DIR / "tiles"

# Input & Model Paths
HDB_MASTERPLAN_GEOJSON_PATH = ROOT_DIR / "web" / "asset" / "MasterPlan2019Buildinglayer.geojson"
YOLO_MODEL_PATH = PIPELINE_DIR / "models" / "yolov8s_solar_seg.pt"
YOLO_MODEL_URL = "https://huggingface.co/finloop/yolov8s-seg-solar-panels/resolve/main/best.pt"

# Intermediate & Output Paths
ENRICHED_PARQUET_PATH = CACHE_DIR / "sg_mainland_roofs.parquet"
NDJSON_FEATURES_PATH = CACHE_DIR / "sg_mainland_roofs.ndjson"
YOLO_CHECKPOINT_PATH = CACHE_DIR / "yolo_supertile_detections.jsonl"

OUTPUT_PMTILES_PATH = ROOT_DIR / "web" / "public" / "data" / "sg_mainland_roofs.pmtiles"
OUTPUT_INDEX_JSON_PATH = ROOT_DIR / "web" / "public" / "data" / "sg_mainland_index.json"

# Mainland Singapore Bounding Box (south, west, north, east)
PILOT_BBOX = (1.2350, 103.6000, 1.4720, 104.0450)
PILOT_NAME = "Mainland Singapore (All 5 Regions)"

# Offshore Island Planning Areas to exclude (Jurong Island, Sentosa, Tekong, Ubin, Southern Islands)
EXCLUDED_PLANNING_AREAS = {
    "Western Islands",
    "Southern Islands",
    "North-Eastern Islands",
}

# Imagery & Adaptive Zoom Configuration
# Roofs < 1,500 m^2 (landed homes, smaller commercial/HDB) -> Zoom 19 (~0.30 m/px)
# Roofs >= 1,500 m^2 (warehouses, factories, malls) -> Zoom 18 (~0.60 m/px)
IMAGERY_TILE_URL = os.getenv(
    "IMAGERY_TILE_URL",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
)
SMALL_ROOF_ZOOM = int(os.getenv("SMALL_ROOF_ZOOM", "19"))
LARGE_ROOF_ZOOM = int(os.getenv("LARGE_ROOF_ZOOM", "18"))
ADAPTIVE_ZOOM_AREA_M2 = float(os.getenv("ADAPTIVE_ZOOM_AREA_M2", "1500.0"))

TILE_WORKERS = int(os.getenv("TILE_WORKERS", "24"))
YOLO_BATCH_SIZE = int(os.getenv("YOLO_BATCH_SIZE", "32"))
YOLO_CONF_THRESHOLD = float(os.getenv("YOLO_CONF_THRESHOLD", "0.25"))

# Minimum roof footprint area (m^2) — 50 m^2 captures terrace houses while skipping bus stops/sheds
MIN_ROOF_AREA_M2 = 50.0

# Category-Specific Usable Roof Area Ratios
USABLE_RATIO_COMMERCIAL_INDUSTRIAL = 0.65
USABLE_RATIO_LANDED_RESIDENTIAL = 0.45
USABLE_RATIO_HDB = 0.40

# Singapore Solar Sizing Constants
POWER_DENSITY_KWP_PER_M2 = 0.20    # ~200 Wp/m^2 modern monocrystalline panels
SPECIFIC_YIELD_KWH_PER_KWP = 1280  # Typical SG specific yield (kWh/kWp/year)
COMMERCIAL_TARIFF_SGD_PER_KWH = 0.28
CO2_KG_PER_KWH = 0.4057            # EMA grid emission factor
