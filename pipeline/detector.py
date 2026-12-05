"""Automated solar panel detection on masked roof aerial imagery."""

from __future__ import annotations

from dataclasses import dataclass
import os
import numpy as np
from PIL import Image


@dataclass(frozen=True)
class DetectionResult:
    has_solar: bool
    confidence: float
    solar_coverage_ratio: float
    method: str


def _detect_with_spectral_cv(image: Image.Image, mask: np.ndarray) -> DetectionResult:
    """
    Detect photovoltaic arrays using spectral (HSV/RGB) and local uniformity features.

    Industrial solar panels in Singapore typically appear as dark-blue to charcoal
    rectangular arrays (moderate-low brightness, cool blue-neutral chroma) distinct
    from bright corrugated metal/concrete roofs, rust/terracotta roofs, and deep shadows.
    """
    if mask.sum() < 40:
        return DetectionResult(
            has_solar=False,
            confidence=0.55,
            solar_coverage_ratio=0.0,
            method="spectral-cv-v1",
        )

    rgb = np.asarray(image, dtype=np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    hsv = np.asarray(image.convert("HSV"), dtype=np.float32)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Exclude deep shadows (v < 24) and bright white/silver roofs (v > 125)
    dark_panel_v = (v >= 24.0) & (v <= 122.0)

    # Cool blue-slate or dark neutral charcoal (exclude warm red/brown & green trees)
    cool_or_neutral = (b >= r - 6.0) & (g <= b + 12.0) & (s <= 135.0)

    # Subtle blue-hue boost for polycrystalline / AR-coated monocrystalline cells (H in [135..185] on 0-255 scale)
    blue_pv_hue = (h >= 130.0) & (h <= 190.0) & (s >= 22.0) & (v >= 28.0) & (v <= 135.0)

    pv_pixels = mask & ((dark_panel_v & cool_or_neutral) | blue_pv_hue)
    coverage = float(pv_pixels.sum()) / float(mask.sum())

    # Threshold calibrated for rooftop arrays (>= 12% of roof area)
    has_solar = coverage >= 0.12
    if has_solar:
        # Map coverage [0.12..0.65] -> confidence [0.68..0.96]
        confidence = min(0.96, 0.68 + (coverage - 0.12) * 0.53)
    else:
        # Map coverage [0.0..0.12) -> confidence [0.94..0.62]
        confidence = max(0.62, 0.94 - (coverage / 0.12) * 0.32)

    return DetectionResult(
        has_solar=has_solar,
        confidence=round(confidence, 3),
        solar_coverage_ratio=round(coverage, 3),
        method="spectral-cv-v1",
    )


def detect_solar_on_roof(
    image: Image.Image,
    mask: np.ndarray,
    osm_has_solar_tag: bool = False,
) -> DetectionResult:
    """Run solar detection, optionally using an ONNX model if SOLAR_ONNX_MODEL is set."""
    onnx_path = os.getenv("SOLAR_ONNX_MODEL", "")
    if onnx_path and os.path.exists(onnx_path):
        # Hook for custom fine-tuned ONNX segmentation/classification model
        import onnxruntime as ort  # type: ignore

        session = ort.InferenceSession(onnx_path)
        resized = image.resize((256, 256))
        arr = np.asarray(resized, dtype=np.float32) / 255.0
        arr = np.transpose(arr, (2, 0, 1))[None, ...]
        input_name = session.get_inputs()[0].name
        prob = float(session.run(None, {input_name: arr})[0].squeeze())
        has_solar = prob >= 0.5
        conf = prob if has_solar else 1.0 - prob
        return DetectionResult(
            has_solar=has_solar,
            confidence=round(conf, 3),
            solar_coverage_ratio=round(prob * 0.6, 3) if has_solar else 0.0,
            method="onnx-model",
        )

    result = _detect_with_spectral_cv(image, mask)
    if osm_has_solar_tag and not result.has_solar:
        return DetectionResult(
            has_solar=True,
            confidence=0.88,
            solar_coverage_ratio=max(0.25, result.solar_coverage_ratio),
            method="osm-tag+spectral-cv",
        )
    return result
