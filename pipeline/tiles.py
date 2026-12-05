"""Slippy map tile downloader (with parallel prefetching), cache, and masked roof cropper."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import math
from io import BytesIO
from pathlib import Path
import threading
from typing import Iterable

import numpy as np
import requests
from PIL import Image, ImageDraw
from shapely.geometry import Polygon
from tqdm import tqdm

from config import IMAGERY_TILE_URL, IMAGERY_ZOOM, TILE_CACHE_DIR, TILE_WORKERS

TILE_SIZE = 256
HEADERS = {"User-Agent": "SG-Solar-Roofs-Pilot/1.0"}

_thread_local = threading.local()


def _get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(HEADERS)
        adapter = requests.adapters.HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=2)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _thread_local.session = session
    return session


def latlon_to_pixel(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """Convert WGS84 lat/lon to global Web Mercator pixel coordinates."""
    lat_rad = math.radians(lat)
    n = 2.0 ** zoom
    x = (lon + 180.0) / 360.0 * n * TILE_SIZE
    y = (
        (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi)
        / 2.0
        * n
        * TILE_SIZE
    )
    return x, y


def tile_cache_path(z: int, x: int, y: int) -> Path:
    return TILE_CACHE_DIR / str(z) / str(x) / f"{y}.jpg"


def tiles_for_polygon(
    polygon: Polygon,
    zoom: int = IMAGERY_ZOOM,
    padding_px: int = 8,
) -> list[tuple[int, int, int]]:
    """Return all (z, x, y) tiles covering the polygon's padded bounding box."""
    minx, miny, maxx, maxy = polygon.bounds
    px_left, py_top = latlon_to_pixel(maxy, minx, zoom)
    px_right, py_bottom = latlon_to_pixel(miny, maxx, zoom)

    tx_min = (math.floor(px_left) - padding_px) // TILE_SIZE
    tx_max = (math.ceil(px_right) + padding_px) // TILE_SIZE
    ty_min = (math.floor(py_top) - padding_px) // TILE_SIZE
    ty_max = (math.ceil(py_bottom) + padding_px) // TILE_SIZE

    return [
        (zoom, tx, ty)
        for tx in range(tx_min, tx_max + 1)
        for ty in range(ty_min, ty_max + 1)
    ]


def _download_tile_to_disk(z: int, x: int, y: int) -> bool:
    """Download a single tile to disk cache if missing."""
    cpath = tile_cache_path(z, x, y)
    if cpath.exists() and cpath.stat().st_size > 0:
        return True

    url = IMAGERY_TILE_URL.format(z=z, x=x, y=y)
    session = _get_session()
    resp = session.get(url, timeout=20)
    resp.raise_for_status()
    img = Image.open(BytesIO(resp.content)).convert("RGB")
    cpath.parent.mkdir(parents=True, exist_ok=True)
    # Write via temp file in same directory to avoid partial reads
    tmp_path = cpath.with_suffix(".tmp.jpg")
    img.save(tmp_path, format="JPEG", quality=92)
    tmp_path.replace(cpath)
    return True


def prefetch_tiles(
    polygons: Iterable[Polygon],
    zoom: int = IMAGERY_ZOOM,
    max_workers: int = TILE_WORKERS,
) -> tuple[int, int]:
    """Deduplicate and download all required aerial tiles concurrently."""
    unique_tiles: set[tuple[int, int, int]] = set()
    for poly in polygons:
        unique_tiles.update(tiles_for_polygon(poly, zoom=zoom))

    missing_tiles = [
        t for t in unique_tiles
        if not (tile_cache_path(*t).exists() and tile_cache_path(*t).stat().st_size > 0)
    ]
    if not missing_tiles:
        return len(unique_tiles), 0

    failed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_download_tile_to_disk, z, x, y): (z, x, y) for z, x, y in missing_tiles}
        for fut in tqdm(as_completed(futures), total=len(futures), desc="Prefetching tiles"):
            try:
                fut.result()
            except Exception:
                failed += 1

    return len(unique_tiles), failed


def fetch_tile(z: int, x: int, y: int) -> Image.Image:
    """Fetch a single 256x256 aerial tile from disk cache (or network fallback)."""
    cpath = tile_cache_path(z, x, y)
    if not (cpath.exists() and cpath.stat().st_size > 0):
        _download_tile_to_disk(z, x, y)
    return Image.open(cpath).convert("RGB")


def crop_roof_image(
    polygon: Polygon,
    zoom: int = IMAGERY_ZOOM,
    padding_px: int = 8,
) -> tuple[Image.Image, np.ndarray]:
    """Stitch covering tiles and return (cropped_rgb_image, boolean_roof_mask)."""
    minx, miny, maxx, maxy = polygon.bounds  # lon_min, lat_min, lon_max, lat_max
    px_left, py_top = latlon_to_pixel(maxy, minx, zoom)
    px_right, py_bottom = latlon_to_pixel(miny, maxx, zoom)

    px_left = math.floor(px_left) - padding_px
    py_top = math.floor(py_top) - padding_px
    px_right = math.ceil(px_right) + padding_px
    py_bottom = math.ceil(py_bottom) + padding_px

    tx_min = px_left // TILE_SIZE
    tx_max = px_right // TILE_SIZE
    ty_min = py_top // TILE_SIZE
    ty_max = py_bottom // TILE_SIZE

    mosaic_w = (tx_max - tx_min + 1) * TILE_SIZE
    mosaic_h = (ty_max - ty_min + 1) * TILE_SIZE
    mosaic = Image.new("RGB", (mosaic_w, mosaic_h))

    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            tile_img = fetch_tile(zoom, tx, ty)
            mosaic.paste(tile_img, ((tx - tx_min) * TILE_SIZE, (ty - ty_min) * TILE_SIZE))

    crop_box = (
        px_left - tx_min * TILE_SIZE,
        py_top - ty_min * TILE_SIZE,
        px_right - tx_min * TILE_SIZE,
        py_bottom - ty_min * TILE_SIZE,
    )
    cropped = mosaic.crop(crop_box)

    # Rasterize roof polygon (or multipolygon) into boolean mask
    mask_img = Image.new("L", cropped.size, 0)
    draw = ImageDraw.Draw(mask_img)
    parts = list(polygon.geoms) if polygon.geom_type == "MultiPolygon" else [polygon]
    for part in parts:
        ring_pixels = []
        for lon, lat in part.exterior.coords:
            gx, gy = latlon_to_pixel(lat, lon, zoom)
            ring_pixels.append((gx - px_left, gy - py_top))
        if len(ring_pixels) >= 3:
            draw.polygon(ring_pixels, fill=255)

    mask = np.array(mask_img) > 0
    return cropped, mask
