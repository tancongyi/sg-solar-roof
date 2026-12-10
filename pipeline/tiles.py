"""Adaptive multi-scale slippy map tile prefetcher and 512x512 supertile builder."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
import math
from pathlib import Path
import threading
from typing import Any

from PIL import Image
import requests
from shapely.geometry import Polygon, MultiPolygon
from tqdm import tqdm

from config import (
    ADAPTIVE_ZOOM_AREA_M2,
    IMAGERY_TILE_URL,
    LARGE_ROOF_ZOOM,
    SMALL_ROOF_ZOOM,
    TILE_CACHE_DIR,
    TILE_WORKERS,
)

TILE_SIZE = 256
HEADERS = {"User-Agent": "SG-Solar-Roofs-Mainland/2.0"}

_thread_local = threading.local()


def _get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(HEADERS)
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=48,
            pool_maxsize=48,
            max_retries=2,
        )
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _thread_local.session = session
    return session


def latlon_to_pixel(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """Convert WGS84 lat/lon to global Web Mercator pixel coordinates."""
    lat_rad = math.radians(lat)
    n = 2.0 ** zoom * TILE_SIZE
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def pixel_to_lonlat(gx: float, gy: float, zoom: int) -> tuple[float, float]:
    """Convert global Web Mercator pixel coordinates back to WGS84 (lon, lat)."""
    n = 2.0 ** zoom * TILE_SIZE
    lon = (gx / n) * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * gy / n)))
    lat = math.degrees(lat_rad)
    return lon, lat


def tile_cache_path(z: int, x: int, y: int) -> Path:
    return TILE_CACHE_DIR / str(z) / str(x) / f"{y}.jpg"


def _supertiles_for_geom(geom: Polygon | MultiPolygon, zoom: int) -> list[tuple[int, int, int]]:
    minx, miny, maxx, maxy = geom.bounds
    px_left, py_top = latlon_to_pixel(maxy, minx, zoom)
    px_right, py_bottom = latlon_to_pixel(miny, maxx, zoom)

    tx_min = math.floor(px_left) // TILE_SIZE
    tx_max = math.ceil(px_right) // TILE_SIZE
    ty_min = math.floor(py_top) // TILE_SIZE
    ty_max = math.ceil(py_bottom) // TILE_SIZE

    sx_min = tx_min - (tx_min % 2)
    sx_max = tx_max - (tx_max % 2)
    sy_min = ty_min - (ty_min % 2)
    sy_max = ty_max - (ty_max % 2)

    return [
        (zoom, sx, sy)
        for sx in range(sx_min, sx_max + 1, 2)
        for sy in range(sy_min, sy_max + 1, 2)
    ]


def compute_adaptive_supertiles(buildings: list[dict[str, Any]]) -> list[tuple[int, int, int]]:
    """
    Compute deduplicated 2x2 supertiles (512x512 px each) across Mainland Singapore:
    - Zoom 19 (~0.30 m/px) for roofs < 1,500 m^2 (landed homes, compact arrays)
    - Zoom 18 (~0.60 m/px) for roofs >= 250 m^2 (HDBs, warehouses, commercial blocks)
    """
    supertiles: set[tuple[int, int, int]] = set()
    for b in buildings:
        area = b["roof_area_m2"]
        geom = b["polygon"]
        if area < ADAPTIVE_ZOOM_AREA_M2:
            supertiles.update(_supertiles_for_geom(geom, SMALL_ROOF_ZOOM))
        if area >= 250.0:
            supertiles.update(_supertiles_for_geom(geom, LARGE_ROOF_ZOOM))
    # Sort deterministically (z=18 first, then z=19)
    return sorted(supertiles)


def _download_tile_to_disk(z: int, x: int, y: int) -> bool:
    cpath = tile_cache_path(z, x, y)
    if cpath.exists() and cpath.stat().st_size > 0:
        return True

    session = _get_session()
    url = IMAGERY_TILE_URL.format(z=z, x=x, y=y)
    resp = session.get(url, timeout=20)

    if resp.status_code == 404 and z > 18:
        # Fallback: upsample quadrant from parent z-1 tile
        parent_img = fetch_tile(z - 1, x // 2, y // 2)
        qx = (x % 2) * 128
        qy = (y % 2) * 128
        img = parent_img.crop((qx, qy, qx + 128, qy + 128)).resize((TILE_SIZE, TILE_SIZE), Image.Resampling.BILINEAR)
    else:
        resp.raise_for_status()
        img = Image.open(BytesIO(resp.content)).convert("RGB")

    cpath.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cpath.with_suffix(f".{threading.get_ident()}.tmp.jpg")
    img.save(tmp_path, format="JPEG", quality=90)
    tmp_path.replace(cpath)
    return True


def prefetch_supertile_tiles(
    supertiles: list[tuple[int, int, int]],
    max_workers: int = TILE_WORKERS,
) -> tuple[int, int]:
    """Download all missing 256x256 constituent tiles for the given 2x2 supertiles concurrently."""
    required_tiles: set[tuple[int, int, int]] = set()
    for z, sx, sy in supertiles:
        for dx in (0, 1):
            for dy in (0, 1):
                required_tiles.add((z, sx + dx, sy + dy))

    missing = [
        t for t in required_tiles
        if not (tile_cache_path(*t).exists() and tile_cache_path(*t).stat().st_size > 0)
    ]
    if not missing:
        return len(required_tiles), 0

    print(f"      {len(required_tiles) - len(missing):,} tiles already cached; downloading {len(missing):,} new tiles ({max_workers} workers)...")
    failed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_download_tile_to_disk, z, x, y): (z, x, y) for z, x, y in missing}
        for fut in tqdm(as_completed(futures), total=len(futures), desc="Downloading tiles"):
            try:
                fut.result()
            except Exception:
                failed += 1

    return len(required_tiles), failed


def fetch_tile(z: int, x: int, y: int) -> Image.Image:
    cpath = tile_cache_path(z, x, y)
    if not (cpath.exists() and cpath.stat().st_size > 0):
        _download_tile_to_disk(z, x, y)
    return Image.open(cpath).convert("RGB")


def build_supertile_image(z: int, sx: int, sy: int) -> Image.Image:
    """Stitch the 2x2 tile block anchored at (z, sx, sy) into a 512x512 RGB image."""
    mosaic = Image.new("RGB", (TILE_SIZE * 2, TILE_SIZE * 2))
    for dx in (0, 1):
        for dy in (0, 1):
            try:
                tile_img = fetch_tile(z, sx + dx, sy + dy)
                mosaic.paste(tile_img, (dx * TILE_SIZE, dy * TILE_SIZE))
            except Exception:
                pass
    return mosaic
