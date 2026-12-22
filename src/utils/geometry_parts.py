"""The parts of one kind of a geometry: makeValid() and intersection() give a
GeometryCollection when a polygon has a spike or only touches the other shape
along an edge, and its boundary(), asPolyline()... fail or are None."""

from qgis.core import QgsGeometry, QgsWkbTypes


def _parts(geometry: QgsGeometry, kind, empty: str) -> QgsGeometry:
    if geometry.isEmpty() or geometry.type() == kind:
        return geometry
    found = []
    for part in geometry.asGeometryCollection():
        if part.type() == kind and not part.isEmpty():  # (a nested multi geometry: its parts)
            found.extend(QgsGeometry(piece) for piece in part.asGeometryCollection())
    return QgsGeometry.collectGeometry(found) if found else QgsGeometry.fromWkt(empty)


def polygon_parts(geometry: QgsGeometry) -> QgsGeometry:
    """The polygons of ``geometry`` (as it is when it is one)."""
    return _parts(geometry, QgsWkbTypes.PolygonGeometry, "MultiPolygon EMPTY")


def line_parts(geometry: QgsGeometry) -> QgsGeometry:
    """The lines of ``geometry`` (as it is when it is one)."""
    return _parts(geometry, QgsWkbTypes.LineGeometry, "MultiLineString EMPTY")
