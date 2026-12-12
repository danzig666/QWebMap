"""
blend.py

QGIS layer blending modes as MapLibre's ``*-layer-blend`` (MapLibre 6.18+:
fill, line and raster style layers; the W3C compositing modes).

QGIS composites a layer's whole image onto the layers below with its mode
(QgsMapLayer.blendMode, a QPainter composition mode). MapLibre composites
each style layer onto what is drawn below it: a layer drawn as several style
layers (a fill and its outline) blends each of them, which differs only
where they overlap each other. Markers, labels and circles cannot be
blended (drawn normally, reported).
"""

from typing import Optional

# QPainter::CompositionMode -> MapLibre *-layer-blend.
MAPLIBRE_BLEND = {
    12: "plus-lighter",  # Addition
    13: "multiply",
    14: "screen",
    15: "overlay",
    16: "darken",
    17: "lighten",
    18: "color-dodge",
    19: "color-burn",
    20: "hard-light",
    21: "soft-light",
    22: "difference",
    23: "exclusion",
}
BLENDABLE_TYPES = ("fill", "line", "raster")


def mode_int(mode) -> Optional[int]:
    try:
        return int(getattr(mode, "value", mode))
    except (TypeError, ValueError):
        return None


def layer_blend(layer) -> Optional[str]:
    """The MapLibre blend of a QGIS layer's blending mode; None for normal
    (or a mode without an equivalent)."""
    try:
        mode = mode_int(layer.blendMode())
    except AttributeError:
        return None
    return MAPLIBRE_BLEND.get(mode)


def apply_blend(layer_defs, blend: str) -> list:
    """``<type>-layer-blend`` on the style layers that support it; returns
    the types of those that cannot be blended (drawn normally)."""
    skipped = []
    for layer_def in layer_defs:
        kind = layer_def.get("type")
        if kind in BLENDABLE_TYPES:
            layer_def.setdefault("paint", {})[f"{kind}-layer-blend"] = blend
        elif kind not in skipped:
            skipped.append(kind)
    return skipped
