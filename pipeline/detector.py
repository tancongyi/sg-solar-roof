"""Batched GPU YOLOv8s-seg rooftop solar panel detector with resumable supertile checkpoints."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from typing import Any

import numpy as np
import requests
import shapely
from shapely import STRtree
from shapely.geometry import Polygon
import torch
from tqdm import tqdm
from ultralytics import YOLO

from config import (
    YOLO_BATCH_SIZE,
    YOLO_CHECKPOINT_PATH,
    YOLO_CONF_THRESHOLD,
    YOLO_MODEL_PATH,
    YOLO_MODEL_URL,
)
from fetch_footprints import project_to_svy21
from tiles import TILE_SIZE, build_supertile_image, pixel_to_lonlat


def ensure_yolo_weights() -> None:
    if YOLO_MODEL_PATH.exists() and YOLO_MODEL_PATH.stat().st_size > 1_000_000:
        return
    print(f"      Downloading pretrained YOLOv8s-seg solar model from {YOLO_MODEL_URL}...")
    YOLO_MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(YOLO_MODEL_URL, timeout=120)
    resp.raise_for_status()
    YOLO_MODEL_PATH.write_bytes(resp.content)


def _load_checkpoint() -> dict[str, list[dict[str, Any]]]:
    done: dict[str, list[dict[str, Any]]] = {}
    if not YOLO_CHECKPOINT_PATH.exists():
        return done
    with open(YOLO_CHECKPOINT_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                done[rec["k"]] = rec["p"]
            except Exception:
                continue
    return done


def run_supertile_gpu_inference(
    supertiles: list[tuple[int, int, int]],
    batch_size: int = YOLO_BATCH_SIZE,
    conf_threshold: float = YOLO_CONF_THRESHOLD,
) -> list[tuple[Polygon, float]]:
    """
    Run batched YOLOv8s-seg inference across 512x512 aerial supertiles on CUDA GPU,
    checkpointing processed supertiles to JSONL and returning WGS84 solar panel polygons + confidences.
    """
    ensure_yolo_weights()
    checkpoint_map = _load_checkpoint()

    todo = [st for st in supertiles if f"{st[0]}/{st[1]}/{st[2]}" not in checkpoint_map]
    if todo:
        device = 0 if torch.cuda.is_available() else "cpu"
        dev_label = torch.cuda.get_device_name(0) if device == 0 else "CPU"
        print(
            f"      Running YOLOv8s-seg on {len(todo):,} supertiles "
            f"({len(checkpoint_map):,} already cached) using {dev_label}..."
        )
        model = YOLO(str(YOLO_MODEL_PATH))

        YOLO_CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
        batches = [todo[i : i + batch_size] for i in range(0, len(todo), batch_size)]

        with (
            ThreadPoolExecutor(max_workers=8) as io_pool,
            open(YOLO_CHECKPOINT_PATH, "a", encoding="utf-8") as ckpt_f,
        ):
            # Pre-submit first batch image stitching so disk I/O overlaps GPU compute
            next_imgs_fut = io_pool.submit(
                lambda b=batches[0]: [build_supertile_image(*st) for st in b]
            )
            pending_lines: list[str] = []

            for b_idx, batch_sts in enumerate(tqdm(batches, desc="GPU solar inference")):
                imgs = next_imgs_fut.result()
                if b_idx + 1 < len(batches):
                    nxt = batches[b_idx + 1]
                    next_imgs_fut = io_pool.submit(
                        lambda b=nxt: [build_supertile_image(*st) for st in b]
                    )

                results = model.predict(
                    imgs,
                    imgsz=512,
                    conf=conf_threshold,
                    iou=0.5,
                    half=(device == 0),
                    device=device,
                    verbose=False,
                )

                for (z, sx, sy), res in zip(batch_sts, results):
                    key = f"{z}/{sx}/{sy}"
                    det_polys: list[dict[str, Any]] = []
                    if res.boxes is not None and len(res.boxes) > 0 and res.masks is not None and res.masks.xy is not None:
                        confs = res.boxes.conf.cpu().numpy()
                        for mask_xy, conf_val in zip(res.masks.xy, confs):
                            if len(mask_xy) < 3:
                                continue
                            # Convert supertile pixel (0..512) -> global Web Mercator -> WGS84 (lon, lat)
                            gx_base = sx * TILE_SIZE
                            gy_base = sy * TILE_SIZE
                            coords = [
                                pixel_to_lonlat(gx_base + float(px), gy_base + float(py), z)
                                for px, py in mask_xy
                            ]
                            if coords[0] != coords[-1]:
                                coords.append(coords[0])
                            if len(coords) >= 4:
                                poly = Polygon(coords)
                                if not poly.is_valid:
                                    poly = poly.buffer(0)
                                if not poly.is_empty:
                                    det_polys.append(
                                        {
                                            "c": round(float(conf_val), 3),
                                            "w": poly.wkb_hex,
                                        }
                                    )
                    checkpoint_map[key] = det_polys
                    pending_lines.append(json.dumps({"k": key, "p": det_polys}, separators=(",", ":")))

                if len(pending_lines) >= 320:
                    ckpt_f.write("\n".join(pending_lines) + "\n")
                    ckpt_f.flush()
                    pending_lines.clear()

            if pending_lines:
                ckpt_f.write("\n".join(pending_lines) + "\n")
                ckpt_f.flush()
    else:
        print(f"      All {len(supertiles):,} supertiles loaded from GPU checkpoint!")

    # Collect all detected solar polygons across requested supertiles
    all_solar_polys: list[tuple[Polygon, float]] = []
    for z, sx, sy in supertiles:
        for item in checkpoint_map.get(f"{z}/{sx}/{sy}", ()):
            g = shapely.from_wkb(bytes.fromhex(item["w"]))
            if g is not None and not g.is_empty:
                all_solar_polys.append((g, float(item["c"])))

    print(f"      Total segmented solar array masks across Mainland SG: {len(all_solar_polys):,}")
    return all_solar_polys


def assign_solar_detections_to_buildings(
    buildings: list[dict[str, Any]],
    solar_detections: list[tuple[Polygon, float]],
) -> None:
    """
    Spatially intersect YOLOv8s-seg solar panel masks (in SVY21 meters) onto building footprints,
    computing per-roof `has_solar`, `confidence`, and `solar_coverage_ratio` in-place.
    """
    if not solar_detections:
        for b in buildings:
            b["has_solar"] = False
            b["confidence"] = 0.88
            b["solar_coverage_ratio"] = 0.0
            b["detection_method"] = "yolov8s-seg-gpu"
        return

    det_geoms_wgs = np.array([d[0] for d in solar_detections], dtype=object)
    det_confs = np.array([d[1] for d in solar_detections], dtype=np.float32)
    det_geoms_svy = shapely.make_valid(project_to_svy21(det_geoms_wgs))

    bldg_geoms_wgs = np.array([b["polygon"] for b in buildings], dtype=object)
    bldg_geoms_svy = shapely.make_valid(project_to_svy21(bldg_geoms_wgs))

    det_tree = STRtree(det_geoms_svy)
    b_hits, d_hits = det_tree.query(bldg_geoms_svy, predicate="intersects")

    # Group intersecting solar mask indices per building
    grouped: dict[int, list[int]] = {}
    for bi, di in zip(b_hits.tolist(), d_hits.tolist()):
        grouped.setdefault(int(bi), []).append(int(di))

    for idx, b in enumerate(buildings):
        hit_ids = grouped.get(idx)
        if not hit_ids:
            b["has_solar"] = False
            b["confidence"] = 0.88
            b["solar_coverage_ratio"] = 0.0
            b["detection_method"] = "yolov8s-seg-gpu"
            continue

        roof_svy = bldg_geoms_svy[idx]
        roof_area = max(1.0, b["roof_area_m2"])
        try:
            clipped_parts = [
                shapely.intersection(roof_svy, det_geoms_svy[di], grid_size=0.01)
                for di in hit_ids
            ]
            unioned_solar = shapely.union_all(clipped_parts, grid_size=0.01)
            solar_area_m2 = float(shapely.area(unioned_solar))
        except shapely.errors.GEOSException:
            # Fallback if precision snapping still encounters degenerate sliver
            clipped_parts = [
                shapely.intersection(roof_svy.buffer(0), det_geoms_svy[di].buffer(0))
                for di in hit_ids
            ]
            solar_area_m2 = float(sum(shapely.area(p) for p in clipped_parts))
        coverage = min(1.0, solar_area_m2 / roof_area)
        max_conf = float(np.max(det_confs[hit_ids]))

        # Require at least 2.5 m^2 of segmented panel area (~1-2 standard PV modules) and >= 1.2% roof coverage
        if solar_area_m2 >= 2.5 and coverage >= 0.012:
            b["has_solar"] = True
            b["confidence"] = round(min(0.99, max(0.55, max_conf)), 3)
            b["solar_coverage_ratio"] = round(coverage, 3)
        else:
            b["has_solar"] = False
            b["confidence"] = 0.82
            b["solar_coverage_ratio"] = 0.0
        b["detection_method"] = "yolov8s-seg-gpu"
