"""Dash arrays that differ per feature (``line-dasharray`` with ["match",
["get", ...]]: QGIS's data-defined dash patterns and pen styles) keep the
exact length of their pattern.

Stock MapLibre passes a feature's pattern length, in line widths, as a whole
number (a Uint16 vertex attribute): 5.71 widths were drawn as 6, up to
a third too long or short for a short pattern, and a pattern under one width
divided by zero. Its fraction now goes along in the attribute's unused first
component, in 1/1024 (constant dash arrays are uniforms: 0 there, exact).
"""

EDITS = [
    ("both", """
        array.emplace(index, 0, fromPos.y, fromPos.height, fromPos.width, 0, toPos.y, toPos.height, toPos.width);""", """
        const fraction = (width) => Math.round((width - Math.floor(width)) * 1024);
        array.emplace(index, fraction(fromPos.width), fromPos.y, fromPos.height, Math.floor(fromPos.width), fraction(toPos.width), toPos.y, toPos.height, Math.floor(toPos.width));""", 1),
    ("main", "dasharray_from.w", "(dasharray_from.w+dasharray_from.x/1024.0)", 4),
    ("main", "dasharray_to.w", "(dasharray_to.w+dasharray_to.x/1024.0)", 4),
]
