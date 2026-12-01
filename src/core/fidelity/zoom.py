"""
zoom.py

Conversions between QGIS map scales and MapLibre zoom levels.

The exporter's scale ↔ zoom convention is ``scale(z) = TOP_SCALE / 2**z``
(``TOP_SCALE`` is the historical ``_TOP_SCALE`` of this plugin). Fractional
zooms are preserved so that scale breakpoints between integer zooms survive
the conversion.

QGIS shows a rule when ``maximumScale <= scale <= minimumScale`` (0 means
unbounded). ``minimumScale`` is therefore the zoomed-*out* limit and
``maximumScale`` the zoomed-*in* limit.
"""

import math
from typing import Dict, Optional, Tuple

from .model import ZoomInterval

# QGIS map scale of MapLibre zoom 0 at 96 DPI in a Web Mercator project:
# 40075016.68557849 m / 512 px x 96 px/in / 0.0254 m/in. For another project
# CRS the scale of the same ground resolution is this value divided by the
# Mercator units per map unit (≈ cos(latitude) for projected metre CRSs).
WEB_MERCATOR_TOP_SCALE = 40075016.68557849 / 512.0 * 96.0 / 0.0254
# Historical plugin constant (≈ 1.4174 × the value above): scale-dependent
# rules switched about half a zoom level late.
LEGACY_TOP_SCALE = 419311712.0

TOP_SCALE = WEB_MERCATOR_TOP_SCALE
# Project map units per screen millimetre at zoom 0: the browser's Mercator
# metres per mm over the Mercator units per map unit. It is TOP_SCALE / 1000
# for metre CRSs only: QGIS's scale counts metres, not degrees or feet.
MAP_UNITS_PER_MM_0 = WEB_MERCATOR_TOP_SCALE / 1000.0
MAX_TILE_ZOOM = 22
# From this last tile zoom on, tiles hold their geometry on a 8192-step grid
# (GDAL's default 4096 below): the browser magnifies the last tiles up to
# zoom 22, where a 4096-grid vertex steps 1-2 px (street and parcel maps).
FINE_GRID_ZOOM = 18


def tile_grid(max_zoom) -> int:
    """MVT extent (grid steps per tile side) of an export whose last tile
    zoom is ``max_zoom``."""
    return 8192 if max_zoom is not None and int(max_zoom) >= FINE_GRID_ZOOM else 4096


def configure(top_scale: float, map_units_per_mm_0: Optional[float] = None) -> None:
    """Set the scale of zoom 0 for this export (see ``WEB_MERCATOR_TOP_SCALE``)
    and the project map units per mm at zoom 0 (default: a metre CRS's)."""
    global TOP_SCALE, MAP_UNITS_PER_MM_0  # pylint: disable=global-statement
    if map_units_per_mm_0 is None:
        map_units_per_mm_0 = top_scale / 1000.0
    for value in (top_scale, map_units_per_mm_0):
        if value <= 0 or not math.isfinite(value):
            raise ValueError(f"Invalid top scale {value!r}")
    TOP_SCALE = float(top_scale)
    MAP_UNITS_PER_MM_0 = float(map_units_per_mm_0)


def zoom_to_scale(zoom: float) -> float:
    return TOP_SCALE / (2.0 ** zoom)


def map_units_per_mm(zoom: float) -> float:
    """Project map units of one screen millimetre at (fractional) ``zoom``."""
    return MAP_UNITS_PER_MM_0 / (2.0 ** zoom)


def scale_of_map_units_per_px(map_units_per_px: float) -> float:
    """QGIS map scale at ``map_units_per_px`` project map units per CSS px
    (96 DPI). It counts metres, so a degree or a foot is not one metre."""
    return map_units_per_px / (MAP_UNITS_PER_MM_0 * 25.4 / 96.0) * TOP_SCALE


def scale_to_zoom(scale: float) -> float:
    if scale <= 0 or not math.isfinite(scale):
        raise ValueError(f"Scale must be positive and finite, got {scale!r}")
    return math.log2(TOP_SCALE / scale)


def zoom_scales(top_scale: Optional[float] = None, max_zoom: int = MAX_TILE_ZOOM) -> list:
    """QGIS scale denominators of the web zooms 0..``max_zoom`` (whole
    numbers, as a QGIS scale list holds them) for a project whose zoom 0
    is at ``top_scale`` (default: this export's)."""
    top = TOP_SCALE if top_scale is None else float(top_scale)
    return [max(1, round(top / 2.0 ** z)) for z in range(max_zoom + 1)]


def _scale_zoom(scale: float) -> float:
    """scale_to_zoom, a zoom's scale rounded to a whole number (a QGIS
    scale list, zoom_scales) read as that zoom: 1:1066 is zoom 19 exactly,
    not 19.0004 (which tiled zoom 19 for a layer hidden from it on)."""
    zoom = scale_to_zoom(scale)
    nearest = round(zoom)
    if abs(zoom_to_scale(nearest) - scale) <= 0.5 + 1e-9:
        return float(nearest)
    return zoom


def interval_from_scales(minimum_scale: float, maximum_scale: float,
                         floor_zoom: float = 0.0) -> ZoomInterval:
    """Visibility interval of a QGIS scale range (0 = unbounded)."""
    low = floor_zoom
    if minimum_scale and minimum_scale > 0:
        low = max(floor_zoom, _scale_zoom(minimum_scale))
    high: Optional[float] = None
    if maximum_scale and maximum_scale > 0:
        high = _scale_zoom(maximum_scale)
    interval = ZoomInterval(_snap(low), None if high is None else _snap(high))
    return interval


def _snap(zoom: float, eps: float = 1e-6) -> float:
    """Snap values within ``eps`` of an integer (float noise from log2)."""
    nearest = round(zoom)
    return float(nearest) if abs(zoom - nearest) < eps else zoom


def tile_min_zoom(minimum_scale: float) -> int:
    """First integer tile zoom needed by a rule with this ``minimumScale``."""
    interval = interval_from_scales(minimum_scale, 0)
    return max(0, min(MAX_TILE_ZOOM, int(math.floor(interval.min_zoom + 1e-9))))


def tile_max_zoom(maximum_scale: float) -> int:
    """Last integer tile zoom needed by a rule with this ``maximumScale``."""
    interval = interval_from_scales(0, maximum_scale)
    if interval.max_zoom is None:
        return MAX_TILE_ZOOM
    return max(0, min(MAX_TILE_ZOOM, int(math.ceil(interval.max_zoom - 1e-9)) - 1))


def fit_zoom(width_m: float, height_m: float, min_zoom: float, max_zoom: float,
             viewport=(1280, 800), padding: float = 0.9) -> float:
    """MapLibre zoom (512 px tiles) at which a Web Mercator extent of
    ``width_m`` x ``height_m`` fills a typical browser window, clamped to the
    exported zooms. Used for the viewers' start view: opening at the minimum
    zoom shows the whole earth when the export starts at zoom 0."""
    earth = 40075016.68557849
    fits = []
    for size_m, pixels in ((width_m, viewport[0]), (height_m, viewport[1])):
        if size_m > 0:
            fits.append(math.log2(pixels * padding * earth / (512.0 * size_m)))
    zoom = min(fits) if fits else float(min_zoom)
    return round(max(float(min_zoom), min(float(max_zoom), zoom)), 2)


def note_tile_zooms(style: dict, layer_zooms: Dict[str, Tuple[int, int]], source_name: str) -> None:
    """Record on each data layer the zooms whose tiles hold its dataset
    (``q2vt:tiles``, inclusive: the tile writer's CONF) and the archive's last
    zoom on the style, for publishing.zoom_bridge."""
    if not layer_zooms:
        return
    for layer_def in style.get("layers", []):
        zooms = layer_zooms.get(layer_def.get("source-layer"))
        if layer_def.get("source") == source_name and zooms is not None:
            layer_def.setdefault("metadata", {})["q2vt:tiles"] = [int(zooms[0]), int(zooms[1])]
    style.setdefault("metadata", {})["q2vt:tiles-max-zoom"] = max(high for _, high in layer_zooms.values())


def stand_in_zooms(zooms: Dict[str, Tuple[int, int]], roles: Dict[str, set],
                   excluded: set) -> Dict[str, Tuple[int, int]]:
    """``zooms`` (dataset -> inclusive tile zooms) with the datasets that
    first appear at a zoom N also written into the tiles of N - 1: their
    stand-in data, drawn while the tiles of N load after a fast zoom-in
    (publishing.zoom_bridge hides it below N).

    ``roles``: dataset -> its (QGIS layer, rule type) pairs. A dataset taking
    over from another of the same role that ends at N - 1 (a rule of the
    next scale range, a symbol's per-zoom copy) gets none: that one is drawn
    on from its own tiles meanwhile (it would be drawn twice). Not before
    the archive's first zoom, nor for ``excluded`` datasets (point clusters
    and displacement, grouped per zoom; labels the viewer places itself)."""
    if not zooms:
        return dict(zooms)
    first = min(low for low, _ in zooms.values())
    ends = {}
    for name, (_, high) in zooms.items():
        for role in roles.get(name, ()):
            ends.setdefault(role, set()).add(high)
    out = dict(zooms)
    for name, (low, high) in zooms.items():
        if low <= first or name in excluded or not roles.get(name):
            continue
        if any(low - 1 in ends.get(role, ()) for role in roles[name]):
            continue
        out[name] = (low - 1, high)
    return out
