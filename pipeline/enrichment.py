"""OneMap address/postal enrichment and Singapore solar potential sizing."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import threading
from typing import Any

import requests
from tqdm import tqdm

from config import (
    CO2_KG_PER_KWH,
    COMMERCIAL_TARIFF_SGD_PER_KWH,
    ONEMAP_API_TOKEN,
    ONEMAP_CACHE_PATH,
    ONEMAP_REVGEOCODE_URL,
    ONEMAP_SEARCH_URL,
    ONEMAP_WORKERS,
    POWER_DENSITY_KWP_PER_M2,
    SPECIFIC_YIELD_KWH_PER_KWP,
    USABLE_ROOF_RATIO,
)

_thread_local = threading.local()


def _get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16, max_retries=1)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _thread_local.session = session
    return session


class OneMapEnricher:
    """Enrich roof coordinates with OneMap address and postal code (with disk cache)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[str, dict[str, str]] = {}
        if ONEMAP_CACHE_PATH.exists():
            with open(ONEMAP_CACHE_PATH, "r", encoding="utf-8") as f:
                self._cache = json.load(f)

    def save(self) -> None:
        ONEMAP_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            payload = dict(self._cache)
        with open(ONEMAP_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def lookup(
        self,
        building_id: str,
        lat: float,
        lon: float,
        fallback_name: str = "",
        fallback_address: str = "",
        fallback_postal: str = "",
    ) -> dict[str, str]:
        with self._lock:
            if building_id in self._cache:
                return self._cache[building_id]

        result = {
            "building_name": fallback_name,
            "address": fallback_address,
            "postal_code": fallback_postal,
        }

        session = _get_session()
        try:
            if ONEMAP_API_TOKEN:
                resp = session.get(
                    ONEMAP_REVGEOCODE_URL,
                    params={"location": f"{lat},{lon}", "buffer": 40, "addressType": "All"},
                    headers={"Authorization": ONEMAP_API_TOKEN},
                    timeout=8,
                )
                if resp.ok:
                    info = resp.json().get("GeocodeInfo", [])
                    if info:
                        top = info[0]
                        result["building_name"] = top.get("BUILDINGNAME", "") or fallback_name
                        blk = top.get("BLOCK", "")
                        road = top.get("ROAD", "")
                        result["address"] = " ".join(p for p in [blk, road] if p).strip() or fallback_address
                        result["postal_code"] = top.get("POSTALCODE", "") or fallback_postal
            elif fallback_postal or fallback_address or fallback_name:
                query = fallback_postal or fallback_address or fallback_name
                resp = session.get(
                    ONEMAP_SEARCH_URL,
                    params={"searchVal": query, "returnGeom": "N", "getAddrDetails": "Y"},
                    timeout=8,
                )
                if resp.ok:
                    results = resp.json().get("results", [])
                    if results:
                        top = results[0]
                        bname = top.get("BUILDING", "")
                        if bname and bname != "NIL":
                            result["building_name"] = bname
                        addr = top.get("ADDRESS", "")
                        if addr and addr != "NIL":
                            result["address"] = addr
                        postal = top.get("POSTAL", "")
                        if postal and postal != "NIL":
                            result["postal_code"] = postal
        except requests.RequestException:
            pass

        with self._lock:
            self._cache[building_id] = result
        return result

    def prefetch_buildings(
        self,
        buildings: list[dict[str, Any]],
        max_workers: int = ONEMAP_WORKERS,
    ) -> None:
        """Concurrently enrich buildings that require network calls to OneMap."""
        to_query = []
        with self._lock:
            for b in buildings:
                if b["id"] in self._cache:
                    continue
                if ONEMAP_API_TOKEN or b["postal_code"] or b["address"] or b["building_name"]:
                    to_query.append(b)
                else:
                    self._cache[b["id"]] = {
                        "building_name": "",
                        "address": "",
                        "postal_code": "",
                    }

        if not to_query:
            return

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [
                pool.submit(
                    self.lookup,
                    b["id"],
                    b["centroid"][0],
                    b["centroid"][1],
                    b["building_name"],
                    b["address"],
                    b["postal_code"],
                )
                for b in to_query
            ]
            for _ in tqdm(as_completed(futures), total=len(futures), desc="Enriching addresses"):
                pass
        self.save()


def compute_solar_potential(roof_area_m2: float) -> dict[str, Any]:
    """Compute Singapore commercial/industrial rooftop solar sizing metrics."""
    usable_area_m2 = round(roof_area_m2 * USABLE_ROOF_RATIO, 1)
    potential_kwp = round(usable_area_m2 * POWER_DENSITY_KWP_PER_M2, 1)
    annual_kwh = round(potential_kwp * SPECIFIC_YIELD_KWH_PER_KWP)
    annual_savings_sgd = round(annual_kwh * COMMERCIAL_TARIFF_SGD_PER_KWH)
    annual_co2_tons = round((annual_kwh * CO2_KG_PER_KWH) / 1000.0, 1)

    return {
        "usable_area_m2": usable_area_m2,
        "potential_kwp": potential_kwp,
        "annual_kwh": annual_kwh,
        "annual_savings_sgd": annual_savings_sgd,
        "annual_co2_tons": annual_co2_tons,
    }
