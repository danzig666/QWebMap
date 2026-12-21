"""4.28 export speed-ups that are not about the numbers in the tiles (those are
compared in test_memory_chains / test_marker_points): the datasets read and
pruned with SQLite give what QGIS / OGR give, a network output folder keeps
its work files on this computer (logs copied next to the output), and the
export log names the slowest layers."""

import os
import sqlite3
import sys
import tempfile

import pytest

from osgeo import ogr
from qgis.core import (QgsCoordinateTransformContext, QgsFeature, QgsField, QgsFields, QgsGeometry,
                       QgsVectorFileWriter, QgsVectorLayer, QgsWkbTypes, QgsCoordinateReferenceSystem)
from qgis.PyQt.QtCore import QVariant

from q2vt_fixtures import reset_project

HERE = os.path.dirname(os.path.abspath(__file__))


def _gpkg(path):
    fields = QgsFields()
    for name, kind in (("name", QVariant.String), ("q2vt_property_a", QVariant.Double),
                       ("q2vt_property_b", QVariant.Int), ("keep", QVariant.Int)):
        fields.append(QgsField(name, kind))
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    writer = QgsVectorFileWriter.create(path, fields, QgsWkbTypes.Point,
                                        QgsCoordinateReferenceSystem("EPSG:3857"),
                                        QgsCoordinateTransformContext(), options)
    features = []
    for number in range(7):
        feature = QgsFeature(fields)
        feature.setAttributes([f"n{number}", number / 3, number, 10 * number])
        feature.setGeometry(QgsGeometry.fromWkt(f"POINT({number} {2 * number})"))
        features.append(feature)
    writer.addFeatures(features)
    del writer


def test_sqlite_dataset_info_and_pruning_match_ogr(plugin, tmp_path):
    from q2vt_plugin.src.core.datasets import ExportedDataset, drop_fields, gpkg_info  # pylint: disable=import-error
    path = str(tmp_path / "l00t00d01.gpkg")
    _gpkg(path)
    layer = QgsVectorLayer(path, "l", "ogr")
    info = gpkg_info(path)
    assert info.count == layer.featureCount() == 7
    assert info.fields == [f.name() for f in layer.fields() if f.name() != "fid"]
    assert drop_fields(path, info.table, ["q2vt_property_a", "q2vt_property_b"])
    dataset = ogr.Open(path)
    ogr_layer = dataset.GetLayer(0)
    definition = ogr_layer.GetLayerDefn()
    assert [definition.GetFieldDefn(i).GetName() for i in range(definition.GetFieldCount())] == ["name", "keep"]
    assert [(f.GetField("name"), f.GetField("keep"), f.GetGeometryRef().GetX()) for f in ogr_layer] == \
        [(f"n{n}", 10 * n, float(n)) for n in range(7)]
    dataset = None
    assert gpkg_info(str(tmp_path / "missing.gpkg")) is None
    handle = ExportedDataset(path, "l00t00d01", 7, lambda: QgsVectorLayer(path, "l00t00d01", "ogr"))
    assert (handle.source(), handle.name(), handle.featureCount()) == (path, "l00t00d01", 7)
    assert handle.crs().authid() == "EPSG:3857"  # anything else opens the layer


def test_a_network_output_folder_works_on_this_computer(plugin, tmp_path, monkeypatch):
    from q2vt_plugin.src.publishing import controller  # pylint: disable=import-error
    from q2vt_plugin.src.publishing.models import LayerConfig, PublicationProfile  # pylint: disable=import-error
    sys.path.insert(0, HERE)
    from test_publishing_pipeline import EXTENT, _parcels  # pylint: disable=import-error
    monkeypatch.setenv("Q2VT_LOCAL_WORK", "1")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "local"))
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = PublicationProfile(title="Hálózat", slug="halozat", locale="hu")
    profile.view.min_zoom, profile.view.max_zoom = 12, 13
    output = tmp_path / "share"
    profile.output.local_directory = str(output)
    profile.layers = [LayerConfig(parcels.id())]
    publication_dir, work_dir = controller.publication_dirs(profile)
    assert work_dir.startswith(str(tmp_path / "local")) and publication_dir == str(output / "halozat")
    assert controller.cache_dir(profile).startswith(str(tmp_path / "local"))
    result = controller.export_local(project, profile, EXTENT)
    assert result.export_dir.startswith(work_dir)
    assert os.path.exists(os.path.join(result.release.release_dir, "data", "map.pmtiles"))
    copied = output / ".q2vt-work" / "halozat" / os.path.basename(result.export_dir)
    assert (copied / "export_log.txt").exists() and (copied / "fidelity_report.html").exists()
    assert not (copied / "tiles.mbtiles").exists()  # only the logs next to the output
    monkeypatch.setenv("Q2VT_LOCAL_WORK", "0")
    assert controller.publication_dirs(profile)[1] == str(output / ".q2vt-work" / "halozat")


def test_the_log_names_the_slowest_layers(plugin, tmp_path):
    from q2vt_plugin.src.qgis2vectortiles import QGIS2VectorTiles  # pylint: disable=import-error
    from qgis.core import QgsRectangle
    project = reset_project()
    slow = QgsVectorLayer("Point?crs=EPSG:3857", "Lassú réteg", "memory")
    project.addMapLayer(slow)
    exporter = QGIS2VectorTiles(extent=QgsRectangle(0, 0, 1, 1), output_dir=str(tmp_path), serve=False)
    messages = []
    exporter._log = messages.append  # pylint: disable=protected-access
    exporter.layer_seconds = {"datasets": {slow.id(): 12.4, "other": 0.2}, "tiles": {slow.id(): 3.0}}
    exporter._log_slowest_layers()  # pylint: disable=protected-access
    assert messages == [". Slowest layers: Lassú réteg 15 s (datasets 12 s, tiles 3 s)"]
    # Debrecen: a layer's tiles in pieces made side by side add up to more
    # seconds than the tiles took; the log says so.
    exporter.tile_pieces = {slow.id(): 26}
    exporter._log_slowest_layers()  # pylint: disable=protected-access
    assert messages[-1] == ". Slowest layers: Lassú réteg 15 s (datasets 12 s, tiles 3 s in 26 parallel pieces)"


def test_merge_reads_the_parts_in_tile_order(plugin, tmp_path):
    """A tile at one address in several parts: their layers in the parts'
    order; a tile of one part kept as it is."""
    import zlib
    from q2vt_plugin.src.core.tiles_generator import merge_mbtiles  # pylint: disable=import-error

    def part(path, layer, tiles):
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE metadata (name text, value text)")
            conn.execute("CREATE TABLE tiles (zoom_level integer, tile_column integer, tile_row integer, "
                         "tile_data blob, UNIQUE (zoom_level, tile_column, tile_row))")
            name = layer.encode()
            message = b"\x0a" + bytes([len(name)]) + name + b"\x28\x80\x20"
            body = b"\x1a" + bytes([len(message)]) + message
            for z, x, y in reversed(tiles):  # stored out of order
                compressor = zlib.compressobj(9, zlib.DEFLATED, 31)
                conn.execute("INSERT INTO tiles VALUES (?, ?, ?, ?)",
                             (z, x, y, compressor.compress(body) + compressor.flush()))
        return body
    paths = [str(tmp_path / f"{n}.mbtiles") for n in "abc"]
    bodies = [part(paths[0], "first", [(2, 0, 0), (2, 1, 1)]), part(paths[1], "second", [(2, 1, 1), (3, 0, 0)]),
              part(paths[2], "third", [(2, 1, 1)])]
    out = str(tmp_path / "out.mbtiles")
    merge_mbtiles(paths, out, 2, 3, workers=3)
    with sqlite3.connect(out) as conn:
        tiles = {(z, x, y): d for z, x, y, d in conn.execute("SELECT * FROM tiles")}
    with sqlite3.connect(paths[0]) as conn:
        single = conn.execute("SELECT tile_data FROM tiles WHERE zoom_level = 2 AND tile_column = 0").fetchone()[0]
    assert set(tiles) == {(2, 0, 0), (2, 1, 1), (3, 0, 0)}
    assert tiles[(2, 0, 0)] == single  # copied, not gzipped again
    assert zlib.decompress(tiles[(2, 1, 1)], 47) == bodies[0] + bodies[1] + bodies[2]


def test_fast_marker_lines_are_placed_by_the_browser(plugin, tmp_path, monkeypatch):
    """The "fast marker lines" option: screen-size interval markers are not
    computed per zoom but drawn by MapLibre along the lines (reported)."""
    import json as _json  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.publishing.controller import export_local  # pylint: disable=import-error
    from q2vt_plugin.src.publishing.models import LayerConfig, PublicationProfile  # pylint: disable=import-error
    sys.path.insert(0, HERE)
    from test_memory_chains import _lines  # pylint: disable=import-error
    from test_publishing_pipeline import EXTENT  # pylint: disable=import-error
    monkeypatch.setenv("Q2VT_WORKERS", "0")

    def export(name, fast):
        project = reset_project()
        roads = _lines(str(tmp_path / f"{name}_roads.gpkg"))
        project.addMapLayer(roads)
        profile = PublicationProfile(title="Utak", slug="utak", locale="hu")
        profile.view.min_zoom, profile.view.max_zoom = 12, 14
        profile.output.local_directory = str(tmp_path / name)
        profile.output.reuse_unchanged = False
        profile.output.fast_markers = fast
        profile.layers = [LayerConfig(roads.id())]
        result = export_local(project, profile, EXTENT)
        with open(os.path.join(result.export_dir, "style", "style.json"), encoding="utf-8") as handle:
            style = _json.load(handle)
        with open(os.path.join(result.export_dir, "fidelity_report.json"), encoding="utf-8") as handle:
            report = _json.load(handle)
        return style, report
    exact_style, exact_report = export("exact", False)
    fast_style, fast_report = export("fast", True)
    def line_markers(style):
        return [layer for layer in style["layers"] if layer.get("type") == "symbol"
                and layer.get("layout", {}).get("symbol-placement") == "line"]
    def point_sources(style):  # the datasets (materialized markers: one per zoom band)
        return {layer.get("source-layer") for layer in style["layers"] if layer.get("source-layer")}
    # Exact: the browser places them only beyond the archive's last zoom.
    assert min(layer.get("minzoom", 0) for layer in line_markers(fast_style)) == 12
    assert all(layer.get("minzoom", 0) > 14 for layer in line_markers(exact_style))
    assert len(point_sources(exact_style)) > len(point_sources(fast_style))
    assert any("Fast marker lines" in d["message"] for d in fast_report["diagnostics"])
    assert not any("Fast marker lines" in d["message"] for d in exact_report["diagnostics"])


def test_fast_marker_option_round_trip(plugin):
    from q2vt_plugin.src.publishing.models import PublicationProfile  # pylint: disable=import-error
    from q2vt_plugin.src.publishing.profile import dumps, load_profile  # pylint: disable=import-error
    profile = PublicationProfile(title="T", slug="t")
    profile.output.fast_markers = True
    assert '"fastMarkers": true' in dumps(profile)
    assert load_profile(dumps(profile)).output.fast_markers is True
    assert load_profile(dumps(PublicationProfile(title="T", slug="t"))).output.fast_markers is False


def test_zoom_band_pieces_give_the_tiles_of_one_run(plugin, tmp_path, monkeypatch):
    """A layer tiled in bands of zoom levels: the same tiles as one ogr2ogr
    run, also for a dataset whose last zoom falls inside a band (the writer
    simplifies a dataset's last zoom differently)."""
    import random as _random  # pylint: disable=import-outside-toplevel
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    from q2vt_plugin.src.core.datasets import ExportedDataset  # pylint: disable=import-error
    rng = _random.Random(4)
    names = {"l00t00d01r00g00c00o03i09s00": (3, 9), "l00t00d01r00g00c00o05i05s00": (5, 5)}
    fields = QgsFields()
    fields.append(QgsField("k", QVariant.Int))

    def datasets(folder):
        os.makedirs(folder, exist_ok=True)
        out = []
        for name in names:
            path = os.path.join(folder, f"{name}.gpkg")
            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = "GPKG"
            writer = QgsVectorFileWriter.create(path, fields, QgsWkbTypes.Polygon,
                                                QgsCoordinateReferenceSystem("EPSG:3857"),
                                                QgsCoordinateTransformContext(), options)
            features = []
            for number in range(300):
                x, y = 2110000 + rng.uniform(0, 30000), 6010000 + rng.uniform(0, 30000)
                size = rng.uniform(20, 400)
                feature = QgsFeature(fields)
                feature.setAttributes([number])
                feature.setGeometry(QgsGeometry.fromWkt(
                    f"POLYGON(({x} {y}, {x + size} {y + size * 0.1}, {x + size * 0.8} {y + size}, "
                    f"{x + size * 0.1} {y + size * 0.7}, {x} {y}))"))
                features.append(feature)
            writer.addFeatures(features)
            del writer
            out.append(ExportedDataset(path, name, 300, None))
        return out

    def tiles(folder, single):
        rng.seed(4)
        layers = datasets(folder)
        if single:
            monkeypatch.setenv("Q2VT_SINGLE_OGR2OGR", "1")
        else:
            monkeypatch.delenv("Q2VT_SINGLE_OGR2OGR", raising=False)
            monkeypatch.setattr(tiles_generator.GDALTilesGenerator, "_pieces",
                                lambda self, members, target: [(8, 9, 1.0), (5, 7, 1.0), (3, 4, 1.0)])
            monkeypatch.setattr(tiles_generator.GDALTilesGenerator, "_cpu_num", lambda self: 2)
        generator = tiles_generator.GDALTilesGenerator(
            layers, {"layers": []}, folder, QgsRectangle(2110000, 6010000, 2140000, 6040000), 100, None,
            layer_zooms=names, layer_groups={"one": list(names)})
        generator.generate()
        out = {}
        with sqlite3.connect(os.path.join(folder, "tiles.mbtiles")) as conn:
            for z, x, y, data in conn.execute("SELECT * FROM tiles"):
                from publishing import mvt  # pylint: disable=import-outside-toplevel
                out[(z, x, y)] = {name: [(f["type"], tuple(f["geometry"])) for f in layer["features"]]
                                  for name, layer in mvt.decode(data, geometry=True).items()}
        return out
    one = tiles(str(tmp_path / "one"), True)
    bands = tiles(str(tmp_path / "bands"), False)
    assert one == bands and any(z == 5 for z, _, _ in one)


def test_features_under_half_a_pixel_are_left_out_below_the_last_tile_zoom(tmp_path):
    """A fill dataset's features smaller than ``min_feature_px`` (CSS px,
    both sides of their bounding box) are not in the tiles of the zooms
    where they are that small; at the dataset's last tile zoom (magnified
    beyond it) every feature is. Datasets that may not drop features (not
    in ``small_datasets``) keep all."""
    import random as _random  # pylint: disable=import-outside-toplevel
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    from q2vt_plugin.src.core.datasets import ExportedDataset  # pylint: disable=import-error
    from publishing import mvt  # pylint: disable=import-outside-toplevel
    rng = _random.Random(7)
    small, kept = "l00t00d01r00g00c00o03i09s00", "l00t00d02r00g00c00o03i09s00"
    fields = QgsFields()
    fields.append(QgsField("k", QVariant.Int))
    sizes = {}

    def dataset(folder, name):
        rng.seed(7)  # the same features in both
        path = os.path.join(folder, f"{name}.gpkg")
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        writer = QgsVectorFileWriter.create(path, fields, QgsWkbTypes.Polygon,
                                            QgsCoordinateReferenceSystem("EPSG:3857"),
                                            QgsCoordinateTransformContext(), options)
        features = []
        for number in range(300):
            x, y = 2110000 + rng.uniform(0, 30000), 6010000 + rng.uniform(0, 30000)
            size = rng.uniform(20, 400)
            sizes[number] = size
            feature = QgsFeature(fields)
            feature.setAttributes([number])
            feature.setGeometry(QgsGeometry.fromWkt(
                f"POLYGON(({x} {y}, {x + size} {y}, {x + size} {y + size * 0.5}, {x} {y}))"))
            features.append(feature)
        writer.addFeatures(features)
        del writer
        return ExportedDataset(path, name, 300, None)

    folder = str(tmp_path)
    layers = [dataset(folder, small), dataset(folder, kept)]
    style = {"layers": [{"id": n, "type": "fill", "source": "t", "source-layer": n} for n in (small, kept)]}
    generator = tiles_generator.GDALTilesGenerator(
        layers, style, folder, QgsRectangle(2110000, 6010000, 2140000, 6040000), 100, None,
        layer_zooms={small: (3, 9), kept: (3, 9)}, layer_groups={"one": [small, kept]},
        min_feature_px=0.5, small_datasets={small})
    generator.generate()
    found = {}
    with sqlite3.connect(os.path.join(folder, "tiles.mbtiles")) as conn:
        for z, _x, _y, data in conn.execute("SELECT * FROM tiles"):
            for name, layer in mvt.decode(data).items():
                found.setdefault((name, z), set()).update(f["properties"]["k"] for f in layer["features"])
    px0 = 40075016.68557849 / 512.0
    # The same features in both (the writer drops those that collapse to
    # nothing at the zoom anyway), but under the limit.
    assert found[(small, 9)] == found[(kept, 9)]
    for zoom in (7, 8):
        limit = 0.5 * px0 / 2 ** zoom
        assert found[(small, zoom)] == {k for k in found[(kept, zoom)] if sizes[k] >= limit}, zoom
        assert found[(small, zoom)] < found[(kept, zoom)], zoom
    assert (small, 5) not in found and (kept, 5) in found  # all under the limit there


def test_a_line_cut_on_the_grid_keeps_its_course(plugin):
    """_cut_on_grid: the pieces lie each in one grid cell, follow the line
    end to end (each starts where the last ended) and add up to its length."""
    import math as _math  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    size = 1000.0
    line = [(-2500.0, -300.0), (3700.0, 4100.0), (3700.0, 9000.0), (-1999.0, 9000.0)]
    pieces = tiles_generator._cut_on_grid(line, size)  # pylint: disable=protected-access
    half = tiles_generator.WORLD_HALF
    assert len(pieces) > 10 and pieces[0][0] == line[0] and pieces[-1][-1] == line[-1]
    for before, after in zip(pieces, pieces[1:]):
        assert before[-1] == after[0]
    for piece in pieces:
        xs = [_math.floor((x + half) / size + 1e-9 * (1 if x == piece[0][0] else 0)) for x, _ in piece]
        cx = {_math.floor(((a[0] + b[0]) / 2 + half) / size) for a, b in zip(piece, piece[1:])}
        cy = {_math.floor(((a[1] + b[1]) / 2 + half) / size) for a, b in zip(piece, piece[1:])}
        assert len(cx) == 1 and len(cy) == 1, piece
        assert xs
    length = lambda pts: sum(_math.dist(a, b) for a, b in zip(pts, pts[1:]))  # noqa: E731
    assert sum(length(p) for p in pieces) == pytest.approx(length(line))


def test_long_lines_are_tiled_from_grid_cut_pieces_with_the_same_tiles(plugin, tmp_path, monkeypatch):
    """GDAL cuts a feature at every tile of its bounding box: long diagonal
    lines (sea routes, outlines of large polygons) took hours. From the zoom
    where that is far more tiles than the lines pass, they are tiled from a
    copy cut along the tile grid: every tile has the same line inside it,
    with the same properties."""
    import math as _math  # pylint: disable=import-outside-toplevel
    import random as _random  # pylint: disable=import-outside-toplevel
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    from q2vt_plugin.src.core.datasets import ExportedDataset  # pylint: disable=import-error
    from publishing import mvt  # pylint: disable=import-outside-toplevel
    name = "l00t00d01r00g01c01o03i11s00"
    fields = QgsFields()
    fields.append(QgsField("k", QVariant.Int))
    monkeypatch.setattr(tiles_generator, "_LONG_LINE_TILES", 2000)

    def tiles(folder, cut):
        os.makedirs(folder, exist_ok=True)
        rng = _random.Random(3)
        path = os.path.join(folder, f"{name}.gpkg")
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        writer = QgsVectorFileWriter.create(path, fields, QgsWkbTypes.LineString,
                                            QgsCoordinateReferenceSystem("EPSG:3857"),
                                            QgsCoordinateTransformContext(), options)
        features = []
        for number in range(12):
            x, y = 2000000 + rng.uniform(0, 50000), 6000000 + rng.uniform(0, 50000)
            points = [(x + i * 6000 + rng.uniform(-900, 900), y + i * 5000 + rng.uniform(-900, 900))
                      for i in range(40)]
            feature = QgsFeature(fields)
            feature.setAttributes([number])
            feature.setGeometry(QgsGeometry.fromWkt(
                "LINESTRING(" + ", ".join(f"{a} {b}" for a, b in points) + ")"))
            features.append(feature)
        writer.addFeatures(features)
        del writer
        if not cut:
            monkeypatch.setattr(tiles_generator, "long_line_zoom", lambda *a: None)
        else:
            monkeypatch.undo()
            monkeypatch.setattr(tiles_generator, "_LONG_LINE_TILES", 2000)
            original = tiles_generator.grid_cut_lines
            monkeypatch.setattr(tiles_generator, "grid_cut_lines",
                                lambda *a, **k: cut_zooms.append(a[3]) or original(*a, **k))
        assert (tiles_generator.long_line_zoom(path, None, 3, 11) is not None) == cut
        style = {"layers": [{"id": "l", "type": "line", "source": "t", "source-layer": name}]}
        generator = tiles_generator.GDALTilesGenerator(
            [ExportedDataset(path, name, 12, None)], style, folder,
            QgsRectangle(1990000, 5990000, 2320000, 6260000), 100, None,
            layer_zooms={name: (3, 11)}, layer_groups={"one": [name]})
        generator.generate()
        out = {}
        with sqlite3.connect(os.path.join(folder, "tiles.mbtiles")) as conn:
            for z, x, y, data in conn.execute("SELECT * FROM tiles"):
                for layer in mvt.decode(data, geometry=True).values():
                    for feature in layer["features"]:
                        key = (z, x, y, feature["properties"]["k"])
                        out[key] = out.get(key, 0.0) + _inside_length(mvt.lines(feature["geometry"]), layer["extent"])
        return {key: value for key, value in out.items() if value > 1}

    cut_zooms = []
    whole = tiles(str(tmp_path / "whole"), False)
    pieces = tiles(str(tmp_path / "pieces"), True)
    assert cut_zooms and max(cut_zooms) == 11 and min(cut_zooms) > 3  # the low zooms whole
    assert whole.keys() == pieces.keys() and len(whole) > 500
    for key, value in whole.items():
        assert pieces[key] == pytest.approx(value, rel=0.03, abs=8), key
    assert max(_math.floor(k[0]) for k in whole) == 11


def _inside_length(geometry, extent):
    """Length of a decoded MVT line inside its tile (not its buffer)."""
    import math as _math  # pylint: disable=import-outside-toplevel
    total = 0.0
    for line in geometry:
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            # Clip the segment to [0, extent] (Liang-Barsky).
            t0, t1, dx, dy = 0.0, 1.0, x1 - x0, y1 - y0
            for p, q in ((-dx, x0), (dx, extent - x0), (-dy, y0), (dy, extent - y0)):
                if p == 0:
                    if q < 0:
                        break
                    continue
                r = q / p
                if p < 0:
                    t0 = max(t0, r)
                else:
                    t1 = min(t1, r)
            else:
                if t1 > t0:
                    total += (t1 - t0) * _math.hypot(dx, dy)
    return total


def test_merged_zoomed_out_tiles_join_features_of_one_style_per_tile(plugin, tmp_path, monkeypatch):
    """LayerConfig.zoomed_out "merged": below its zoom a layer's fills and
    outlines are tiled from copies whose features of one style (equal field
    values but ids) are joined per tile - far fewer features, the same area
    of each style, no inner outlines; from that zoom on the tiles are those
    of an unmerged export."""
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    from q2vt_plugin.src.core.datasets import ExportedDataset  # pylint: disable=import-error
    from publishing import mvt  # pylint: disable=import-outside-toplevel
    fill, outline = "l00t00d01r00g02c02o10i15s00", "l00t00d01r00g02c01o10i15s00"
    fields = QgsFields()
    fields.append(QgsField("q2vt_orig_id", QVariant.Int))
    fields.append(QgsField("zone", QVariant.String))

    def write(folder, name, kind):
        path = os.path.join(folder, f"{name}.gpkg")
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        writer = QgsVectorFileWriter.create(path, fields, kind, QgsCoordinateReferenceSystem("EPSG:3857"),
                                            QgsCoordinateTransformContext(), options)
        features = []
        for i in range(40):
            for j in range(40):  # 40 x 40 parcels of 60 m, two zones in stripes
                x, y = 2110000 + i * 60, 6010000 + j * 60
                ring = f"{x} {y}, {x + 60} {y}, {x + 60} {y + 60}, {x} {y + 60}, {x} {y}"
                feature = QgsFeature(fields)
                feature.setAttributes([i * 40 + j, "K1" if (i // 8) % 2 else "K2"])
                feature.setGeometry(QgsGeometry.fromWkt(
                    f"POLYGON(({ring}))" if kind == QgsWkbTypes.Polygon else f"MULTILINESTRING(({ring}))"))
                features.append(feature)
        writer.addFeatures(features)
        del writer
        return ExportedDataset(path, name, len(features), None)

    def tiles(folder, below):
        os.makedirs(folder, exist_ok=True)
        layers = [write(folder, fill, QgsWkbTypes.Polygon), write(folder, outline, QgsWkbTypes.MultiLineString)]
        style = {"layers": [{"id": "f", "type": "fill", "source": "t", "source-layer": fill},
                            {"id": "o", "type": "line", "source": "t", "source-layer": outline}]}
        generator = tiles_generator.GDALTilesGenerator(
            layers, style, folder, QgsRectangle(2109000, 6009000, 2114000, 6014000), 100, None,
            layer_zooms={fill: (10, 15), outline: (10, 15)}, layer_groups={"parcels": [fill, outline]},
            merged={"parcels": below} if below else None)
        generator.generate()
        out = {}
        with sqlite3.connect(os.path.join(folder, "tiles.mbtiles")) as conn:
            for z, x, y, data in conn.execute("SELECT * FROM tiles"):
                out[(z, x, y)] = mvt.decode(data, geometry=True)
        return out

    plain = tiles(str(tmp_path / "plain"), None)
    merged = tiles(str(tmp_path / "merged"), 13)
    assert plain.keys() == merged.keys()

    def area(layer, zone):  # tile units², of one zone's polygons in the tile itself
        total = 0.0
        for feature in layer["features"]:
            if feature["properties"].get("zone") != zone:
                continue
            for ring in mvt.lines(feature["geometry"]):
                clipped = [(min(max(x, 0), layer["extent"]), min(max(y, 0), layer["extent"])) for x, y in ring]
                total += sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(clipped, clipped[1:])) / 2
        return abs(total)

    for address, layers in plain.items():
        z = address[0]
        if z >= 13:  # every feature, as unmerged
            assert merged[address] == layers, address
            continue
        mine, theirs = merged[address], layers
        assert len(mine[fill]["features"]) < len(theirs[fill]["features"]) / 10, address
        assert all("q2vt_orig_id" not in f["properties"] for f in mine[fill]["features"])
        for zone in ("K1", "K2"):
            assert area(mine[fill], zone) == pytest.approx(area(theirs[fill], zone), rel=0.02, abs=50), (address, zone)
        # Outlines: the merged shapes' boundaries, not every parcel's.
        assert len(mine[outline]["features"]) < len(theirs[outline]["features"]) / 10


def _river(folder, name, pieces=1500, step=40.0):
    """A meandering river of ``pieces`` short lines (separate features with
    keys and orders of their own, one style, stored in either direction),
    from west to east; returns the dataset and the river's length."""
    import math as _math  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core.datasets import ExportedDataset  # pylint: disable=import-error
    fields = QgsFields()
    fields.append(QgsField("q2vt_orig_id", QVariant.Int))
    fields.append(QgsField("q2vt_feature_key", QVariant.String))
    fields.append(QgsField("q2vt_property_kind", QVariant.String))
    path = os.path.join(folder, f"{name}.gpkg")
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    writer = QgsVectorFileWriter.create(path, fields, QgsWkbTypes.LineString,
                                        QgsCoordinateReferenceSystem("EPSG:3857"),
                                        QgsCoordinateTransformContext(), options)
    # Nine pieces of ``step`` metres, then one of 15 times that (a reach
    # drawn alone at zooms where the short ones are left out).
    xs = [0.0]
    for i in range(pieces):
        xs.append(xs[-1] + (15 * step if i % 10 == 9 else step))
    points = [(2110000 + x, 6020000 + 3000 * _math.sin(x / 3600)) for x in xs]
    features, length = [], 0.0
    for number in range(pieces):
        (x0, y0), (x1, y1) = points[number], points[number + 1]
        if number % 2:
            (x0, y0), (x1, y1) = (x1, y1), (x0, y0)
        length += _math.hypot(x1 - x0, y1 - y0)
        feature = QgsFeature(fields)
        feature.setAttributes([number, f"k{number}", "river"])
        feature.setGeometry(QgsGeometry.fromWkt(f"LINESTRING({x0} {y0}, {x1} {y1})"))
        features.append(feature)
    writer.addFeatures(features)
    del writer
    return ExportedDataset(path, name, pieces, None), length


def test_chain_lines_joins_where_two_ends_meet(plugin):
    """LineMerge: pieces in either direction joined where exactly two ends
    meet; a junction of three ends three lines; a ring closes."""
    from q2vt_plugin.src.core.tiles_generator import chain_lines  # pylint: disable=import-error
    chains = chain_lines([[(1, 0), (2, 0)], [(0, 0), (1, 0)], [(3, 0), (2, 0)]])
    assert len(chains) == 1 and chains[0][0] in ([(0, 0), (1, 0), (2, 0), (3, 0)],
                                                  [(3, 0), (2, 0), (1, 0), (0, 0)])
    assert sorted(chains[0][1]) == [0, 1, 2]
    assert len(chain_lines([[(0, 0), (1, 0)], [(1, 0), (2, 0)], [(1, 0), (1, 1)]])) == 3
    ring = chain_lines([[(0, 0), (1, 0)], [(1, 0), (1, 1)], [(1, 1), (0, 0)]])
    assert len(ring) == 1 and len(ring[0][0]) == 4 and ring[0][0][0] == ring[0][0][-1]


def test_short_line_pieces_are_joined_where_small_features_are_left_out(plugin, tmp_path, monkeypatch):
    """A river of 1500 pieces of 40 m: where pieces under half a pixel are
    left out (min_feature_px), each piece alone was, and the river broke up
    or vanished; its pieces joined first, the river is whole in those
    tiles, in far fewer features and bytes. At the last zoom every piece is
    as it was, with its key; a joined line of several features has none."""
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    from publishing import mvt  # pylint: disable=import-outside-toplevel
    name = "l00t00d01r00g01c01o03i13s00"
    style = {"layers": [{"id": "r", "type": "line", "source": "t", "source-layer": name,
                         "paint": {"line-width": 1.2, "line-color": "#3366cc"}}]}

    def tiles(folder, join):
        os.makedirs(folder, exist_ok=True)
        dataset, length = _river(folder, name)
        if not join:
            monkeypatch.setattr(tiles_generator.GDALTilesGenerator, "_joinable", lambda self, n: False)
        generator = tiles_generator.GDALTilesGenerator(
            [dataset], style, folder, QgsRectangle(2100000, 6010000, 2290000, 6030000), 100, None,
            layer_zooms={name: (3, 13)}, layer_groups={"river": [name]},
            min_feature_px=0.5, small_datasets={name})
        generator.generate()
        monkeypatch.undo()
        out, size = {}, 0
        with sqlite3.connect(os.path.join(folder, "tiles.mbtiles")) as conn:
            for z, _x, _y, data in conn.execute("SELECT * FROM tiles"):
                size += len(data)
                entry = out.setdefault(z, {"features": 0, "length": 0.0, "keys": set(), "bytes": 0})
                entry["bytes"] += len(data)
                for layer in mvt.decode(data, geometry=True).values():
                    scale = tiles_generator._tile_size(z) / layer["extent"]  # pylint: disable=protected-access
                    for feature in layer["features"]:
                        entry["features"] += 1
                        entry["length"] += _inside_length(mvt.lines(feature["geometry"]), layer["extent"]) * scale
                        entry["keys"].add(feature["properties"].get("q2vt_feature_key"))
        return out, length, size

    plain, length, plain_bytes = tiles(str(tmp_path / "plain"), False)
    joined, _, joined_bytes = tiles(str(tmp_path / "joined"), True)
    print("MEASURE river", round(length), "m; zoom: (features, metres drawn, bytes) plain -> joined")
    for z in sorted(set(plain) | set(joined)):
        a, b = plain.get(z, {}), joined.get(z, {})
        print("MEASURE", z, (a.get("features", 0), round(a.get("length", 0)), a.get("bytes", 0)), "->",
              (b.get("features", 0), round(b.get("length", 0)), b.get("bytes", 0)))
    print("MEASURE archive bytes", plain_bytes, "->", joined_bytes)
    # The last zoom: every piece, as before (with its own key).
    assert joined[13]["features"] == plain[13]["features"] and joined[13]["keys"] == plain[13]["keys"]
    broken = [z for z in range(3, 13) if plain.get(z, {}).get("length", 0.0) < 0.9 * length]
    assert broken  # (the case: the plain river breaks up zoomed out)
    dashed = [z for z in broken if plain.get(z, {}).get("features")]
    assert dashed  # the long reaches alone
    for zoom in broken:  # the whole river, in fewer features than the plain one's reaches
        assert joined[zoom]["length"] == pytest.approx(length, rel=0.03), zoom
        if zoom in dashed:
            assert joined[zoom]["features"] < plain[zoom]["features"] / 5, zoom
    assert joined[3]["keys"] == {None} and joined[3]["features"] < 20


def test_lines_drawn_by_direction_are_not_joined(plugin, tmp_path):
    """A line offset to one side (or a pattern along it) depends on which
    way each piece runs: such datasets are tiled as they are; so are
    polygon outlines and labels."""
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    name = "l00t00d01r00g01c01o03i13s00"

    def joinable(paint, dataset=name):
        style = {"layers": [{"id": "r", "type": "line", "source": "t", "source-layer": dataset, "paint": paint}]}
        generator = tiles_generator.GDALTilesGenerator([], style, str(tmp_path), QgsRectangle(0, 0, 1, 1), 100, None)
        return generator._joinable(dataset)  # pylint: disable=protected-access
    assert not joinable({"line-width": 1, "line-offset": 2})
    assert not joinable({"line-width": 1, "line-pattern": "x"})
    assert not joinable({"line-width": 1, "line-color": ["get", "q2vt_feature_key"]})
    assert joinable({"line-width": 1, "line-dasharray": [2, 1]})
    assert not joinable({"line-width": 1}, "l00t00d01r00g02c01o03i13s00")  # a polygon outline
    assert not joinable({"line-width": 1}, "l00t01d01r00g01c01o03i13s00")  # a label


def test_tile_cache_key_follows_whether_lines_are_joined(plugin, tmp_path):
    """A line offset or pattern added to a joinable dataset's style: its
    cached tiles (of joined pieces, some reversed) are not reused."""
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import export_cache, tiles_generator  # pylint: disable=import-error
    name = "l00t00d01r00g01c01o03i13s00"
    dataset, _length = _river(str(tmp_path), name, pieces=20)
    cache = export_cache.ExportCache(str(tmp_path / "cache"))

    def key(paint):
        style = {"layers": [{"id": "r", "type": "line", "source": "t", "source-layer": name, "paint": paint}]}
        generator = tiles_generator.GDALTilesGenerator(
            [dataset], style, str(tmp_path / "out"), QgsRectangle(2100000, 6010000, 2290000, 6030000), 100,
            None, layer_zooms={name: (3, 13)}, cache=cache, dataset_keys={name: "k"},
            layer_groups={"river": [name]}, min_feature_px=0.5, small_datasets={name})
        generator._zooms = [3, 13]  # pylint: disable=protected-access
        (_owner, value, _members), = generator._tile_groups()  # pylint: disable=protected-access
        return value
    plain = key({"line-width": 1})
    assert plain and plain == key({"line-width": 1})
    assert key({"line-width": 1, "line-offset": 3}) != plain
    assert key({"line-width": 1, "line-pattern": "arrow"}) != plain


def test_a_cancelled_preparation_leaves_no_work_folder(plugin, tmp_path, monkeypatch):
    """Cancel while the joined (merged, grid-cut) copies are written, before
    ogr2ogr runs: the layer_tiles folder of those copies is removed too."""
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    name = "l00t00d01r00g01c01o03i13s00"
    style = {"layers": [{"id": "r", "type": "line", "source": "t", "source-layer": name,
                         "paint": {"line-width": 1}}]}
    dataset, _length = _river(str(tmp_path), name, pieces=200)
    original = tiles_generator.join_lines
    started = []

    def cancelled_join(path, table, outputs, cancelled=None):
        started.append(1)
        original(path, table, dict(list(outputs.items())[:1]))  # a copy written in the folder
        raise tiles_generator.TilesGenerationCancelled("Tile generation cancelled")
    monkeypatch.setattr(tiles_generator, "join_lines", cancelled_join)
    out = tmp_path / "out"
    generator = tiles_generator.GDALTilesGenerator(
        [dataset], style, str(out), QgsRectangle(2100000, 6010000, 2290000, 6030000), 100, None,
        layer_zooms={name: (3, 13)}, layer_groups={"river": [name]},
        min_feature_px=0.5, small_datasets={name})
    with pytest.raises(tiles_generator.TilesGenerationCancelled):
        generator.generate()
    assert started and not (out / "layer_tiles").exists()


def test_unreadable_datasets_raise_runtime_error_and_cancel_is_seen(plugin, tmp_path):
    """A dataset that cannot be opened: RuntimeError (each caller then tiles
    it as it is), not AttributeError. merge_per_tile sees Cancel while it
    unions and writes, not only while it reads."""
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    broken = tmp_path / "broken.gpkg"
    broken.write_bytes(b"not a geopackage")
    for call in (lambda: tiles_generator.merge_per_tile(str(broken), None, {5: str(tmp_path / "m.gpkg")}, False),
                 lambda: tiles_generator.grid_cut_lines(str(broken), None, str(tmp_path / "g.gpkg"), 5),
                 lambda: tiles_generator.join_lines(str(broken), None, {5: (str(tmp_path / "j.gpkg"), 0.0)})):
        with pytest.raises(RuntimeError) as raised:
            call()
        assert not isinstance(raised.value, tiles_generator.TilesGenerationCancelled)
    path = str(tmp_path / "parcels.gpkg")
    source = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    layer = source.CreateLayer("parcels", None, ogr.wkbPolygon)
    for i in range(10):
        feature = ogr.Feature(layer.GetLayerDefn())
        feature.SetGeometry(ogr.CreateGeometryFromWkt(
            f"POLYGON(({i * 10} 0, {i * 10 + 10} 0, {i * 10 + 10} 10, {i * 10} 10, {i * 10} 0))"))
        layer.CreateFeature(feature)
    layer = source = None
    calls = []

    def cancelled():
        calls.append(1)
        return len(calls) > 1  # after the first features were read
    with pytest.raises(tiles_generator.TilesGenerationCancelled):
        tiles_generator.merge_per_tile(path, None, {5: str(tmp_path / "m5.gpkg")}, False, cancelled=cancelled)


def test_the_tiles_of_an_unreadable_merged_or_long_line_dataset_are_made_from_it(plugin, tmp_path,
                                                                                  monkeypatch):
    """merge_per_tile or grid_cut_lines failing (a file locked a moment):
    those zooms are tiled from the dataset as it is, not the export lost."""
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core import tiles_generator  # pylint: disable=import-error
    name = "l00t00d01r00g01c01o03i13s00"
    dataset, _length = _river(str(tmp_path), name, pieces=20)
    generator = tiles_generator.GDALTilesGenerator(
        [dataset], {"layers": []}, str(tmp_path / "out"), QgsRectangle(2100000, 6010000, 2290000, 6030000),
        100, None, layer_zooms={name: (3, 13)})

    def fail(*_args, **_kwargs):
        raise RuntimeError("locked")
    monkeypatch.setattr(tiles_generator, "merge_per_tile", fail)
    monkeypatch.setattr(tiles_generator, "grid_cut_lines", fail)
    target = str(tmp_path / "group_0000.mbtiles")
    merged = generator._merged_jobs(0, target, [dataset], {name: (5, 6, False)}, "o", 80, 2)  # pylint: disable=protected-access
    cut = generator._long_line_jobs(0, target, [dataset], {name: (12, 13)}, {}, "o", 80, 2)  # pylint: disable=protected-access
    assert len(merged) == 2 and len(cut) == 2
    source = dataset.source().split("|layername=")[0]
    for _index, piece, _command, _cost, _owner in merged + cut:
        with open(piece[:-8] + ".vrt", encoding="utf-8") as handle:
            assert source in handle.read()
    # Not cached: the next export makes the merged and cut copies again.
    assert target in generator._fell_back  # pylint: disable=protected-access
    # A dataset gone rather than locked: no OSError while the jobs are costed.
    gone = QgsVectorLayer(f"{tmp_path / 'gone' / name}.gpkg|layername={name}", name, "ogr")
    generator._merged_jobs(0, target, [gone], {name: (5, 6, False)}, "o", 80, 2)  # pylint: disable=protected-access
    generator._long_line_jobs(0, target, [gone], {name: (12, 13)}, {}, "o", 80, 2)  # pylint: disable=protected-access


def test_a_single_part_keeps_bounds_with_an_area(plugin, tmp_path):
    """One dataset of one point: its MBTiles was copied with bounds of no
    width or height (QGIS 4.4 raised opening it), padded only when merged."""
    from q2vt_plugin.src.core.tiles_generator import merge_mbtiles  # pylint: disable=import-error
    part, out = str(tmp_path / "a.mbtiles"), str(tmp_path / "out.mbtiles")
    with sqlite3.connect(part) as conn:
        conn.execute("CREATE TABLE metadata (name text, value text)")
        conn.execute("CREATE TABLE tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob)")
        conn.execute("INSERT INTO metadata VALUES ('bounds', '19.0,47.0,19.0,47.0')")
    merge_mbtiles([part], out, 0, 1)
    with sqlite3.connect(out) as conn:
        west, south, east, north = map(float, conn.execute(
            "SELECT value FROM metadata WHERE name = 'bounds'").fetchone()[0].split(","))
    assert east > west and north > south
    assert (west + east) / 2 == pytest.approx(19) and (south + north) / 2 == pytest.approx(47)
