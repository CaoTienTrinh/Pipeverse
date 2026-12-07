"""Coordinate Reference System conversions (EPSG:3857 <-> WGS84) and Haversine math."""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np
import pandas as pd

EARTH_RADIUS_M = 6378137.0
EARTH_MEAN_KM = 6371.0
_NUM_PAIR_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")


def epsg3857_to_wgs84(x_m: float | np.ndarray, y_m: float | np.ndarray) -> tuple[Any, Any]:
    lng = np.degrees(np.asarray(x_m, dtype=float) / EARTH_RADIUS_M)
    lat = np.degrees(2.0 * np.arctan(np.exp(np.asarray(y_m, dtype=float) / EARTH_RADIUS_M)) - (math.pi / 2.0))
    return lng, lat


def wgs84_to_epsg3857(lng_deg: float | np.ndarray, lat_deg: float | np.ndarray) -> tuple[Any, Any]:
    lat_clamped = np.clip(np.asarray(lat_deg, dtype=float), -85.05112878, 85.05112878)
    x_m = EARTH_RADIUS_M * np.radians(np.asarray(lng_deg, dtype=float))
    y_m = EARTH_RADIUS_M * np.log(np.tan((math.pi / 4.0) + (np.radians(lat_clamped) / 2.0)))
    return x_m, y_m


def haversine_km(
    lng1: pd.Series | np.ndarray,
    lat1: pd.Series | np.ndarray,
    lng2: pd.Series | np.ndarray,
    lat2: pd.Series | np.ndarray,
) -> np.ndarray:
    lon1_r = np.radians(np.asarray(lng1, dtype=float))
    lat1_r = np.radians(np.asarray(lat1, dtype=float))
    lon2_r = np.radians(np.asarray(lng2, dtype=float))
    lat2_r = np.radians(np.asarray(lat2, dtype=float))
    dlon = lon2_r - lon1_r
    dlat = lat2_r - lat1_r
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1_r) * np.cos(lat2_r) * (np.sin(dlon / 2.0) ** 2)
    return EARTH_MEAN_KM * 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def parse_wkt_linestring_3857(wkt_text: Any) -> tuple[float, float, float, float, float] | None:
    """Parse EPSG:3857 WKT LINESTRING -> (length_m, start_lng, start_lat, end_lng, end_lat)."""
    if not isinstance(wkt_text, str):
        return None
    matches = _NUM_PAIR_RE.findall(wkt_text)
    if len(matches) < 2:
        return None
    pts = [(float(x), float(y)) for x, y in matches]
    length_m = sum(
        math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        for i in range(len(pts) - 1)
    )
    s_lng, s_lat = epsg3857_to_wgs84(pts[0][0], pts[0][1])
    e_lng, e_lat = epsg3857_to_wgs84(pts[-1][0], pts[-1][1])
    return (round(float(length_m), 2), float(s_lng), float(s_lat), float(e_lng), float(e_lat))
