"""Exports to zoom 18 and deeper keep their geometry on a 8192-step tile
grid (4096 below): the browser magnifies the last tiles up to zoom 22, where
a vertex of a 4096 grid steps 1-2 px. The clip buffer, the data
simplification and line labels follow the grid."""

import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_end_to_end import export  # noqa: E402,F401  pylint: disable=wrong-import-position,unused-import
from q2vt_fixtures import zoning_layer  # noqa: E402  pylint: disable=wrong-import-position


def _grids(result):
    from publishing import mvt  # pylint: disable=import-error,import-outside-toplevel
    conn = sqlite3.connect(os.path.join(result, "tiles.mbtiles"))
    try:
        rows = conn.execute("SELECT zoom_level, tile_data FROM tiles").fetchall()
    finally:
        conn.close()
    return {(zoom, layer["extent"]) for zoom, data in rows for layer in mvt.decode(data).values()}


@pytest.mark.parametrize("max_zoom, grid", [(17, 4096), (18, 8192)])
def test_the_tile_grid_follows_the_last_zoom(export, tmp_path, max_zoom, grid):  # noqa: F811
    _exporter, result = export(zoning_layer(path=str(tmp_path / "z.gpkg")), min_zoom=max_zoom - 1,
                               max_zoom=max_zoom)
    grids = _grids(result)
    assert grids and {g for _, g in grids} == {grid}, grids


def test_grid_helpers(plugin):
    from q2vt_plugin.src.core import label_lines  # pylint: disable=import-error
    from q2vt_plugin.src.core.fidelity.zoom import tile_grid  # pylint: disable=import-error
    assert (tile_grid(14), tile_grid(17), tile_grid(18), tile_grid(22)) == (4096, 4096, 8192, 8192)
    points = [(100.05, 100.0), (300.05, 100.0)]
    coarse = label_lines.tile_line(points)
    fine = label_lines.tile_line(points, grid=8192)
    # MapLibre's 8192 units: the 4096 grid steps by 2, the 8192 grid by 1.
    assert all(u % 2 == 0 for u, _ in coarse) and fine != coarse
