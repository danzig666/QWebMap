"""Labels whose text and offsets (or frames) use different units: a map-unit
length grows with the map, a screen one does not. Converted once at the
style's min zoom (0 in a Publish export), the mix came out ~1e5 em off or 0
at every zoom; the converter now follows each zoom, also above the tiles'
max zoom (Publish: tiles to 16, the map to 22)."""

import math
import os

import pytest
from qgis.core import Qgis, QgsPalLayerSettings, QgsProperty, QgsTextBackgroundSettings, QgsTextFormat
from qgis.PyQt.QtCore import QSizeF
from qgis.PyQt.QtGui import QColor

from fidelity.diagnostics import DiagnosticCollector

MM = 96 / 25.4
PX_PER_UNIT_Z0 = 512 / 40075016.68557849  # EPSG:3857 map unit (no CRS context)


def _mu(length, zoom):
    """A map-unit length in px at a zoom."""
    return length * PX_PER_UNIT_Z0 * 2 ** zoom


@pytest.fixture
def mc(plugin):
    from q2vt_plugin.src.core import maplibre_converter as module  # pylint: disable=import-error
    module.PropertyExtractor.context = module.ConversionContext(DiagnosticCollector())
    module.PropertyExtractor.context.reference_zoom = 0.0  # a Publish export's min zoom
    return module


@pytest.fixture
def at(mc):
    """A style value at a zoom: a step's output, a literal, a curve's value."""
    def evaluate(value, zoom):
        if isinstance(value, list) and value and value[0] == "step":
            out = value[2]
            for stop, output in zip(value[3::2], value[4::2]):
                if zoom >= stop:
                    out = output
            value = out
        if isinstance(value, list) and value and value[0] == "literal":
            value = value[1]
        if mc.ex.is_zoom_curve(value) and value[0] == "interpolate":
            return mc.ex.evaluate_zoom_curve(value, zoom)
        return value
    return evaluate


def _settings(placement, text_size, text_unit):
    settings = QgsPalLayerSettings()
    settings.placement = placement
    text_format = QgsTextFormat()
    text_format.setSize(text_size)
    text_format.setSizeUnit(text_unit)
    settings.setFormat(text_format)
    return settings


def _text_size(mc, settings):
    return mc.TextPropertyExtractor.get_text_size(settings.format(), settings, 1)


@pytest.mark.parametrize("zoom", [17, 19, 21])
def test_a_mm_offset_of_map_unit_text_keeps_its_size_at_every_zoom(mc, at, zoom):
    """6 map-unit text, 3 mm x offset: one em ratio at zoom 0 was 1.5e5 em
    (the label drawn hundreds of thousands of px away)."""
    settings = _settings(Qgis.LabelPlacement.OverPoint, 6, Qgis.RenderUnit.MapUnits)
    settings.xOffset, settings.yOffset, settings.offsetUnits = 3, 0, Qgis.RenderUnit.Millimeters
    size = _text_size(mc, settings)
    offset = mc.TextPropertyExtractor.get_text_offset(settings, size)
    # MapLibre lays the ems out at the tile zoom, multiplied by the drawn size.
    for drawn in (zoom, zoom + 0.5, zoom + 0.99):
        px = at(offset, drawn)[0] * at(size, drawn)
        assert 3 * MM / 2 ** 0.5 - 0.01 <= px <= 3 * MM * 2 ** 0.5 + 0.01
    assert at(offset, zoom + 0.5)[0] * at(size, zoom + 0.5) == pytest.approx(3 * MM, rel=1e-3)
    # Low zooms (text too small to see) stay within MapLibre's 16-bit offsets.
    assert abs(at(offset, 0)[0]) <= mc.TextPropertyExtractor.MAX_TEXT_OFFSET_EM
    # Over point: drawn as text-translate instead, the mm offset at every zoom.
    translate = mc.TextPropertyExtractor.get_text_offset_translate(settings)
    assert translate == pytest.approx([3 * MM, 0], abs=1e-4)


@pytest.mark.parametrize("zoom", [15, 17, 19, 21])
def test_a_map_unit_distance_of_screen_text_grows_with_the_map(mc, at, zoom):
    """10 pt text, around point at 20 map units / above a line at 10 map units /
    over point offset 30, -30 map units: taken at zoom 0 they were ~1e-5 em,
    the label on its point at every zoom."""
    middle = zoom + 0.5
    around = _settings(Qgis.LabelPlacement.AroundPoint, 10, Qgis.RenderUnit.Points)
    around.dist, around.distUnits = 20, Qgis.RenderUnit.MapUnits
    size = _text_size(mc, around)
    radial = mc.TextPropertyExtractor.get_text_radial_offset(around, size)
    assert at(radial, middle) * size == pytest.approx(_mu(20, middle), rel=1e-3)

    line = _settings(Qgis.LabelPlacement.Line, 10, Qgis.RenderUnit.Points)
    line_settings = line.lineSettings()
    line_settings.setPlacementFlags(Qgis.LabelLinePlacementFlags(2))  # above the line
    line.setLineSettings(line_settings)
    line.dist, line.distUnits = 10, Qgis.RenderUnit.MapUnits
    above = mc.TextPropertyExtractor.get_line_text_offset(line, size)
    assert at(above, middle)[0] == 0
    expected = min(_mu(10, middle) / size, mc.TextPropertyExtractor.MAX_TEXT_OFFSET_EM)
    assert -at(above, middle)[1] == pytest.approx(expected, rel=1e-3)

    over = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    over.xOffset, over.yOffset, over.offsetUnits = 30, -30, Qgis.RenderUnit.MapUnits
    offset = mc.TextPropertyExtractor.get_text_offset(over, size)
    expected = min(_mu(30, middle) / size, mc.TextPropertyExtractor.MAX_TEXT_OFFSET_EM)
    assert at(offset, middle) == pytest.approx([expected, -expected], rel=1e-3)


def test_offsets_in_the_units_of_the_text_stay_one_number(mc):
    """Offset and text in the same kind of unit scale alike: one em value."""
    settings = _settings(Qgis.LabelPlacement.AroundPoint, 6, Qgis.RenderUnit.MapUnits)
    settings.dist, settings.distUnits = 3, Qgis.RenderUnit.MapUnits
    assert mc.TextPropertyExtractor.get_text_radial_offset(
        settings, _text_size(mc, settings)) == pytest.approx(0.5, abs=1e-4)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 12, Qgis.RenderUnit.Pixels)
    settings.xOffset, settings.yOffset, settings.offsetUnits = 6, 3, Qgis.RenderUnit.Pixels
    assert mc.TextPropertyExtractor.get_text_offset(settings, 12) == pytest.approx([0.5, 0.25])


@pytest.mark.parametrize("zoom", [14, 18, 21])
def test_around_point_polygon_distance_in_map_units_is_not_rounded_away(mc, zoom):
    """The viewer scales q2vt:label-around by 2^(zoom - its zoom); taken at
    zoom 0 a 10 map-unit distance rounded to 0 px."""
    settings = _settings(Qgis.LabelPlacement.AroundPoint, 10, Qgis.RenderUnit.Points)
    settings.dist, settings.distUnits = 10, Qgis.RenderUnit.MapUnits
    around = mc.QgisMapLibreStyleExporter._label_around(settings, "AroundPoint")
    assert around["px"] * 2 ** (zoom - around["zoom"]) == pytest.approx(_mu(10, zoom), rel=1e-3)


def test_around_point_polygon_distance_floor_when_outside_is_allowed(mc):
    """QGIS forces at least 2 px on "Around point" when the label may leave
    the polygon (and on "Outside polygons"): then it is never centred on
    the point, even at distance 0."""
    settings = _settings(Qgis.LabelPlacement.AroundPoint, 10, Qgis.RenderUnit.Points)
    settings.dist = 0
    settings.setPolygonPlacementFlags(Qgis.LabelPolygonPlacementFlags(
        Qgis.LabelPolygonPlacementFlag.AllowPlacementInsideOfPolygon
        | Qgis.LabelPolygonPlacementFlag.AllowPlacementOutsideOfPolygon))
    around = mc.QgisMapLibreStyleExporter._label_around(settings, "AroundPoint")
    assert around["px"] == 0 and around["min_px"] == 2
    assert mc.QgisMapLibreStyleExporter._label_around(settings, "OutsidePolygons")["min_px"] == 2
    # Inside only (the default): no floor, centred first at distance 0.
    settings.setPolygonPlacementFlags(Qgis.LabelPolygonPlacementFlags(
        Qgis.LabelPolygonPlacementFlag.AllowPlacementInsideOfPolygon))
    assert "min_px" not in mc.QgisMapLibreStyleExporter._label_around(settings, "AroundPoint")


@pytest.mark.parametrize("override, inside_only, floored", [
    (QgsProperty.fromValue("yes"), True, True),
    (QgsProperty.fromValue("Force"), True, True),
    (QgsProperty.fromExpression("'yes'"), True, True),
    (QgsProperty.fromValue(True), True, True),
    (QgsProperty.fromValue("no"), False, False),
    (QgsProperty.fromValue(False), False, False),
    # Per feature: the layer's static flags stand for it.
    (QgsProperty.fromField("outside_ok"), True, False),
    (QgsProperty.fromExpression("if(\"kind\" = 1, 'yes', 'no')"), False, True),
])
def test_around_point_distance_floor_follows_data_defined_allow_outside(mc, override, inside_only, floored):
    """QGIS applies the data-defined "Allow outside" before it forces the
    2 px floor: a constant "yes" / "force" sets it on a layer allowing only
    inside placement, a constant "no" removes it."""
    settings = _settings(Qgis.LabelPlacement.AroundPoint, 10, Qgis.RenderUnit.Points)
    settings.dist = 0
    flags = Qgis.LabelPolygonPlacementFlag.AllowPlacementInsideOfPolygon
    if not inside_only:
        flags |= Qgis.LabelPolygonPlacementFlag.AllowPlacementOutsideOfPolygon
    settings.setPolygonPlacementFlags(Qgis.LabelPolygonPlacementFlags(flags))
    properties = settings.dataDefinedProperties()
    properties.setProperty(QgsPalLayerSettings.Property.PolygonLabelOutside, override)
    settings.setDataDefinedProperties(properties)
    around = mc.QgisMapLibreStyleExporter._label_around(settings, "AroundPoint")
    assert ("min_px" in around) == floored


def _exporter(mc, maxzoom=16):
    exporter = mc.QgisMapLibreStyleExporter.__new__(mc.QgisMapLibreStyleExporter)
    exporter.pattern_images, exporter.marker_counter, exporter.maxzoom = {}, 0, maxzoom
    exporter.profile = mc.ExportProfile()
    exporter.context = mc.PropertyExtractor.context
    return exporter


def _frame(size_type, size, size_unit, stroke, stroke_unit):
    frame = QgsTextBackgroundSettings()
    frame.setEnabled(True)
    frame.setType(QgsTextBackgroundSettings.ShapeType.ShapeRectangle)
    frame.setSizeType(size_type)
    frame.setSize(QSizeF(*size))
    frame.setSizeUnit(size_unit)
    frame.setStrokeWidth(stroke)
    frame.setStrokeWidthUnit(stroke_unit)
    return frame


@pytest.mark.parametrize("maxzoom", [10, 16, 19])
def test_frames_of_map_unit_text_ramp_at_every_zoom_above_the_tiles(mc, maxzoom):
    """MapLibre lays overscaled tiles out again at each zoom: a frame fitted
    to map-unit text needs its 0.5 -> 1 icon-size ramp at every zoom to 24
    (one curve above maxzoom + 4 was 8x at zoom 20 for tiles to 16)."""
    exporter = _exporter(mc, maxzoom)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 1, Qgis.RenderUnit.MapUnits)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeBuffer, (0.25, 0.25),
                   Qgis.RenderUnit.MapUnits, 0.1, Qgis.RenderUnit.MapUnits)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24,
                 "layout": {"text-size": _text_size(mc, settings), "text-line-height": 1.2},
                 "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    parts = exporter._line_label_zoom_split(layer_def)
    assert [part["minzoom"] for part in parts] == list(range(0, 24))
    for zoom, part in enumerate(parts):
        assert part["maxzoom"] == zoom + 1
        assert part["layout"]["icon-size"] == ["interpolate", ["exponential", 2], ["zoom"],
                                               zoom, 0.5, zoom + 1, 1.0]
    # A map-unit border drawn for each zoom, also above the tiles' max zoom.
    assert len({part["layout"]["icon-image"] for part in parts}) > 20
    curve = exporter._text_fit_icon_size()
    for zoom in (20, 21.5, 22.9):
        assert 0.5 <= mc.ex.evaluate_zoom_curve(curve, zoom) <= 1.0


def test_a_fixed_map_unit_frame_of_screen_text_scales_with_the_map(mc):
    """10 pt text in a fixed 80 x 30 map-unit frame: drawn at zoom 0 its
    sprite was 1 x 1 px with no icon-size (no frame at any zoom)."""
    exporter = _exporter(mc)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeFixed, (80, 30),
                   Qgis.RenderUnit.MapUnits, 2, Qgis.RenderUnit.MapUnits)
    layer_def = {"id": "lbl", "layout": {"text-size": 13.3333}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    image = exporter.pattern_images[layer_def["layout"]["icon-image"]].img_1x
    for zoom in (15, 17.5, 19, 21):
        scale = mc.ex.evaluate_zoom_curve(layer_def["layout"]["icon-size"], zoom)
        # QGIS's box, its border centred on the outline (half of it outside)
        assert image.width * scale == pytest.approx(_mu(80 + 2, zoom), rel=0.02)
        assert image.height * scale == pytest.approx(_mu(30 + 2, zoom), rel=0.02)
    assert "icon-text-fit" not in layer_def["layout"]


@pytest.mark.parametrize("zoom", [15, 17, 19, 21])
def test_a_map_unit_buffer_frame_of_screen_text_grows_with_the_map(mc, at, zoom):
    """10 pt text, a 5 x 3 map-unit buffer with a 1 map-unit border: padding
    and border at zoom 0 were 0 px at every zoom (a bare box hugging the text)."""
    exporter = _exporter(mc)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeBuffer, (5, 3),
                   Qgis.RenderUnit.MapUnits, 1, Qgis.RenderUnit.MapUnits)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24,
                 "layout": {"text-size": 13.3333, "text-line-height": 1.2}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    layout = layer_def["layout"]
    padding = at(layout["icon-text-fit-padding"], zoom)
    low = at(layout["icon-text-fit-padding"], 0)  # the buffer ~0 px: the font's own part
    buffer_x, buffer_y = _mu(5, zoom + 0.5), _mu(3, zoom + 0.5)
    assert padding[1] == padding[3] == pytest.approx(buffer_x, rel=1e-3, abs=1e-3)
    # top and bottom: the buffer plus QGIS's ascent / descent around MapLibre's line box
    assert padding[0] == pytest.approx(buffer_y + low[0], abs=2e-3)
    assert padding[2] == pytest.approx(buffer_y + low[2], abs=2e-3)
    # The border of the zoom's middle, in the frame image's fixed margin.
    meta = exporter.pattern_images[at(layout["icon-image"], zoom)].metadata
    assert meta["content"][0] == pytest.approx(_mu(1, zoom + 0.5) / 2, abs=0.01)
    assert "icon-size" not in layout


@pytest.mark.parametrize("zoom", [15, 19, 21.5, 22])
def test_a_map_unit_over_point_offset_of_screen_text_is_a_px_translate(mc, at, zoom):
    """10 pt text, offset 15, -10 map units: in ems (text-offset, baked into
    each glyph's 16-bit position) a long label wrapped round to the far side
    of its point from zoom 21.5; as text-translate px it is exact at every
    zoom, whole ones too, with no limit."""
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    settings.xOffset, settings.yOffset, settings.offsetUnits = 15, -10, Qgis.RenderUnit.MapUnits
    translate = mc.TextPropertyExtractor.get_text_offset_translate(settings)
    assert translate[:3] == ["interpolate", ["exponential", 2], ["zoom"]]
    stops = list(zip(translate[3::2], (value[1] for value in translate[4::2])))
    x = mc.ex.exponential_zoom_curve([(z, v[0]) for z, v in stops])
    y = mc.ex.exponential_zoom_curve([(z, v[1]) for z, v in stops])
    assert mc.ex.evaluate_zoom_curve(x, zoom) == pytest.approx(_mu(15, zoom), rel=1e-4)
    assert mc.ex.evaluate_zoom_curve(y, zoom) == pytest.approx(_mu(-10, zoom), rel=1e-4)
    # Not turned with the label: QGIS adds the offset after turning it.
    settings.angleOffset = 90
    assert mc.TextPropertyExtractor.get_text_offset_translate(settings) == translate


def test_per_zoom_label_offsets_are_cut_to_the_layer_zooms(mc):
    """A step of per-zoom ems keeps only the stops within the layer's zooms."""
    step = ["step", ["zoom"], ["literal", [0, 1]], 5, ["literal", [0, 2]], 14, ["literal", [0, 3]],
            15, ["literal", [0, 4]], 20, ["literal", [0, 5]]]
    trim = mc.QgisMapLibreStyleExporter._layer_zoom_step
    assert trim({"minzoom": 14, "maxzoom": 20}, step) == [
        "step", ["zoom"], ["literal", [0, 3]], 15, ["literal", [0, 4]]]
    assert trim({"minzoom": 15, "maxzoom": 18}, step) == [0, 4]
    assert trim({}, step) == step
    assert trim({"minzoom": 3}, [0, 1]) == [0, 1]


def test_a_map_unit_border_with_data_defined_colours_grows_around_screen_text(mc, at):
    """10 pt text, 3 x 2 map-unit buffer, 0.5 map-unit border, data-defined
    fill colour: the colour variants kept the border of zoom 0 (none)."""
    from qgis.core import QgsProperty
    exporter = _exporter(mc)
    exporter._distinct_values = lambda source_layer, fields: [("#00ff00",), ("#0000ff",)]
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    settings.dataDefinedProperties().setProperty(
        QgsPalLayerSettings.Property.ShapeFillColor, QgsProperty.fromField(f"{mc._FIELD_PREFIX}_fill"))
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeBuffer, (3, 2),
                   Qgis.RenderUnit.MapUnits, 0.5, Qgis.RenderUnit.MapUnits)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24, "source-layer": "p",
                 "layout": {"text-size": 13.3333, "text-line-height": 1.2}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    image = layer_def["layout"]["icon-image"]
    assert image[0] == "step"
    for zoom in (17, 19, 21):
        variants = at(image, zoom)
        assert variants[0] == "match"
        for name in variants[3::2] + variants[-1:]:
            meta = exporter.pattern_images[name].metadata
            assert meta["content"][0] == pytest.approx(_mu(0.5, zoom + 0.5) / 2, abs=0.01)
    # The zoom-0 images of the variants are not left in the sprite.
    used = {n for v in [image[2]] + image[4::2] for n in v[3::2] + v[-1:]}
    assert set(exporter.pattern_images) == used


@pytest.mark.parametrize("text_unit,text_size", [(Qgis.RenderUnit.Points, 10),
                                                 (Qgis.RenderUnit.MapUnits, 1.5)])
def test_an_ellipse_frame_ring_is_its_border_share_of_the_frame(mc, text_unit, text_size):
    """A map-unit ellipse frame: MapLibre scales the whole image to the text
    plus the buffer, so a border drawn in image px (per zoom, or doubled for
    map-unit text) grew with the frame, a red disc from zoom 20. The ring is
    now the border's share of the estimated frame, the image about its size."""
    exporter = _exporter(mc)
    settings = _settings(Qgis.LabelPlacement.OverPoint, text_size, text_unit)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeBuffer, (3, 2),
                   Qgis.RenderUnit.MapUnits, 0.5, Qgis.RenderUnit.MapUnits)
    frame.setType(QgsTextBackgroundSettings.ShapeType.ShapeEllipse)
    frame.setFillColor(QColor(255, 255, 0))
    frame.setStrokeColor(QColor(255, 0, 0))
    size = _text_size(mc, settings)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24,
                 "layout": {"text-size": size, "text-line-height": 1.2}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    parts = exporter._line_label_zoom_split(layer_def)
    for zoom in (17, 20, 22):
        part = next(p for p in parts if p.get("minzoom", 0) <= zoom < p.get("maxzoom", 24))
        image = exporter.pattern_images[_step_at(part["layout"]["icon-image"], zoom)].img_1x
        text = mc.ex.evaluate_zoom_curve(size, zoom + 0.5)
        width = text * 4 * 0.6 + 2 * _mu(3, zoom + 0.5)  # the estimated frame, roughly
        side = image.width
        assert 32 <= side <= 256
        # The ring across the middle row: the border's share of the frame.
        row = [image.getpixel((x, image.height // 2)) for x in range(side)]
        ring = next(x for x, p in enumerate(row) if p[1] > 150)  # first yellow px
        assert ring / side == pytest.approx(_mu(0.5, zoom + 0.5) / width, rel=0.6, abs=1 / side)
        assert ring < side / 4


def _step_at(value, zoom):
    if isinstance(value, list) and value and value[0] == "step":
        out = value[2]
        for stop, output in zip(value[3::2], value[4::2]):
            if zoom >= stop:
                out = output
        return out
    return value


def _red_run(image, row):
    """Opaque red px from the left edge of an image row (its border)."""
    run = 0
    for x in range(image.width):
        red, green, _, alpha = image.getpixel((x, row))
        if alpha < 128 or red < 128 or green > 128:
            break
        run += 1
    return run


@pytest.mark.parametrize("zoom", [14, 17, 18, 19, 20.5, 22])
def test_a_mm_border_of_a_fixed_map_unit_frame_keeps_its_width(mc, at, zoom):
    """10 pt text in a fixed 20 x 8 map-unit frame with a 0.5 mm border: the
    frame image drawn once was scaled with the map, border included (~6x
    QGIS's width at zoom 20.5, 16x at 22, a hairline below the drawing zoom).
    Each tile zoom now has its image, the border at its px over the scale."""
    exporter = _exporter(mc)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeFixed, (20, 8),
                   Qgis.RenderUnit.MapUnits, 0.5, Qgis.RenderUnit.Millimeters)
    frame.setFillColor(QColor(255, 255, 0))
    frame.setStrokeColor(QColor(255, 0, 0))
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24, "layout": {"text-size": 13.3333}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    layout = layer_def["layout"]
    middle = math.floor(zoom) + 0.5
    images = exporter.pattern_images[at(layout["icon-image"], zoom)]
    scale = mc.ex.evaluate_zoom_curve(layout["icon-size"], middle)
    image, density = images.img_1x, images.density
    # QGIS's box, its border centred on the outline (half of it outside).
    assert image.width / density * scale == pytest.approx(_mu(20, middle) + 0.5 * MM, rel=0.03, abs=1)
    if _mu(8, middle) > 4 * MM:  # smaller frames are all border
        # The border on screen at the zoom's middle: QGIS's 0.5 mm.
        border = _red_run(image, image.height // 2) / density * scale
        assert border == pytest.approx(0.5 * MM, abs=max(0.6, scale / density))
    # Denser images above the drawing zoom (18): the border stays sharp.
    assert density == min(4, 2 ** max(0, math.floor(zoom) + 1 - 18))
    # Zooms whose images are alike share them; none left from the one drawing.
    assert len(exporter.pattern_images) <= 14
    assert set(exporter.pattern_images) == {_step_at(layout["icon-image"], z) for z in range(24)}
    assert _sprite_pixels(exporter) <= mc.QgisMapLibreStyleExporter.FIXED_FRAME_SPRITE_PIXELS


def _sprite_pixels(exporter):
    """Image px of the 1x sprite sheet's frames."""
    return sum(images.img_1x.width * images.img_1x.height for images in exporter.pattern_images.values())


@pytest.mark.parametrize("colours", [16, 64])
def test_the_per_zoom_border_images_of_a_fixed_frame_keep_to_a_sprite_budget(mc, colours):
    """Per-zoom images of a fixed map-unit frame with a mm border, times its
    data-defined colours: up to 8x denser images for each colour made a 35
    megapixel @2x sprite for 16 colours (phones decode the whole sheet).
    Past the budget the images get less dense, then the frame keeps its
    one image per colour (reported)."""
    from qgis.core import QgsProperty
    exporter = _exporter(mc)
    exporter._distinct_values = lambda source_layer, fields: [
        (f"#{i:02x}ff00ff",) for i in range(colours)]
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    settings.dataDefinedProperties().setProperty(
        QgsPalLayerSettings.Property.ShapeFillColor, QgsProperty.fromField(f"{mc._FIELD_PREFIX}_fill"))
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeFixed, (20, 8),
                   Qgis.RenderUnit.MapUnits, 0.5, Qgis.RenderUnit.Millimeters)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24, "source-layer": "p",
                 "layout": {"text-size": 13.3333}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    image = layer_def["layout"]["icon-image"]
    assert _sprite_pixels(exporter) <= mc.QgisMapLibreStyleExporter.FIXED_FRAME_SPRITE_PIXELS
    reported = [d.code for d in exporter.context.diagnostics.items]
    if colours == 16:  # per zoom, less dense
        assert image[0] == "step"
        assert max(images.density for images in exporter.pattern_images.values()) < 4
        assert "Q2VT_PATTERN_APPROXIMATE" not in reported
    else:  # one image per colour, drawn at the frame's zoom
        assert image[0] == "match" and len(exporter.pattern_images) == colours + 1
        assert "Q2VT_PATTERN_APPROXIMATE" in reported


@pytest.mark.parametrize("shape,name", [(QgsTextBackgroundSettings.ShapeType.ShapeEllipse, "ellipse"),
                                        (QgsTextBackgroundSettings.ShapeType.ShapeCircle, "circle"),
                                        (QgsTextBackgroundSettings.ShapeType.ShapeSquare, "square")])
def test_buffer_frames_are_fitted_around_the_text_bounded_by_their_shape(mc, shape, name):
    """QGIS bounds the text by the frame's shape (an ellipse: the text box
    times sqrt(2); a circle: its diagonal; a square: its longer side), adds
    the buffer around that and centres an ellipse's border on its outline.
    The frame was fitted to the bare text box and buffer: ellipses 20-25 %
    smaller than QGIS's. The patched MapLibre enlarges the fitted text box
    of layers flagged q2vt:frame-shape; half the border joins the buffer."""
    exporter = _exporter(mc)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeBuffer, (3, 2),
                   Qgis.RenderUnit.Millimeters, 0.5, Qgis.RenderUnit.Millimeters)
    frame.setType(shape)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24,
                 "layout": {"text-size": 13.3333, "text-line-height": 1.2}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    assert layer_def["metadata"]["q2vt:frame-shape"] == name
    padding = layer_def["layout"]["icon-text-fit-padding"]
    padding = padding[1] if padding[0] == "literal" else padding
    half = 0.25 * MM if name != "square" else 0.0  # a square's image centres its border itself
    assert padding[1] == padding[3] == pytest.approx(3 * MM + half, abs=0.01)
    assert exporter._frame_text_box(frame, 30, 10) == pytest.approx(
        {"ellipse": (30 * 2 ** 0.5, 10 * 2 ** 0.5), "circle": (10 * 10 ** 0.5,) * 2,
         "square": (30, 30)}[name])
    # A rectangle keeps the bare text box (no flag).
    frame.setType(QgsTextBackgroundSettings.ShapeType.ShapeRectangle)
    plain = {"id": "lbl", "minzoom": 0, "maxzoom": 24,
             "layout": {"text-size": 13.3333, "text-line-height": 1.2}, "paint": {}}
    exporter._apply_icon_from_background(plain, frame, "s", settings)
    assert "q2vt:frame-shape" not in plain.get("metadata", {})


def test_a_border_in_another_unit_than_the_buffer_joins_it_per_zoom(mc, at):
    """An ellipse with a 3 x 2 map-unit buffer and a 0.5 mm border: half the
    border lies outside the buffer at every zoom (QGIS strokes the outline
    centred on it)."""
    exporter = _exporter(mc)
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    frame = _frame(QgsTextBackgroundSettings.SizeType.SizeBuffer, (3, 2),
                   Qgis.RenderUnit.MapUnits, 0.5, Qgis.RenderUnit.Millimeters)
    frame.setType(QgsTextBackgroundSettings.ShapeType.ShapeEllipse)
    layer_def = {"id": "lbl", "minzoom": 0, "maxzoom": 24,
                 "layout": {"text-size": 13.3333, "text-line-height": 1.2}, "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)
    for zoom in (15, 19, 21):
        padding = at(layer_def["layout"]["icon-text-fit-padding"], zoom)
        assert padding[1] == pytest.approx(_mu(3, zoom + 0.5) + 0.25 * MM, rel=1e-3)


def test_data_defined_label_placement_is_reported_without_tile_fields(plugin, tmp_path):
    """Data-defined quadrant and offset: the style keeps the static
    values, so the export says so and writes no tile fields for them (a
    data-defined size still gets its field)."""
    import json  # pylint: disable=import-outside-toplevel
    import sys  # pylint: disable=import-outside-toplevel
    from qgis.core import (QgsFeature, QgsGeometry, QgsMarkerSymbol,  # pylint: disable=import-outside-toplevel
                           QgsSingleSymbolRenderer, QgsVectorLayer, QgsVectorLayerSimpleLabeling)
    from q2vt_fixtures import reset_project, to_geopackage  # pylint: disable=import-outside-toplevel
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from test_end_to_end import EXTENT, Feedback  # pylint: disable=import-outside-toplevel,import-error
    from q2vt_plugin.src.qgis2vectortiles import QGIS2VectorTiles  # pylint: disable=import-error,import-outside-toplevel
    layer = QgsVectorLayer("Point?crs=EPSG:3857&field=name:string&field=q:integer&field=s:double",
                           "sites", "memory")
    feature = QgsFeature(layer.fields())
    feature.setAttributes(["Site", 2, 12.0])
    feature.setGeometry(QgsGeometry.fromWkt("POINT(2121000 6021000)"))
    layer.dataProvider().addFeatures([feature])
    layer = to_geopackage(layer, str(tmp_path / "sites.gpkg"))
    layer.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"size": "2"})))
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    settings.fieldName = "name"
    props = settings.dataDefinedProperties()
    P = QgsPalLayerSettings.Property
    props.setProperty(P.OffsetQuad, QgsProperty.fromField("q"))
    props.setProperty(P.OffsetXY, QgsProperty.fromExpression("'1,' || \"q\""))
    props.setProperty(P.Size, QgsProperty.fromField("s"))
    settings.setDataDefinedProperties(props)
    assert _unread(settings) == ["OffsetQuad", "OffsetXY"]
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    reset_project(layer)
    out = tmp_path / "out"
    out.mkdir()
    result = QGIS2VectorTiles(min_zoom=10, max_zoom=12, extent=EXTENT, output_dir=str(out),
                              feedback=Feedback(), serve=False).convert_project_to_vector_tiles()
    report = json.load(open(os.path.join(result, "fidelity_report.json"), encoding="utf-8"))
    messages = [d.get("message", "") for d in report["diagnostics"]
                if d["code"] == "Q2VT_DDP_NO_EMITTER"]
    assert any("OffsetQuad, OffsetXY" in m for m in messages), messages
    from qgis.core import QgsRuleBasedLabeling  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core.ddp_fetcher import DataDefinedPropertiesFetcher  # pylint: disable=import-error,import-outside-toplevel
    fields = [name for _, _, name in
              DataDefinedPropertiesFetcher(QgsRuleBasedLabeling.Rule(settings.__class__(settings)),
                                           1000).fetch()]
    assert len(fields) == 1 and "size" in fields[0], fields


def test_rules_under_an_inactive_parent_do_not_count_for_label_obstacles(mc):
    """QGIS draws no rule under a switched-off group: its over-point child
    does not stop the layer's symbols blocking labels."""
    from qgis.core import QgsRuleBasedLabeling, QgsVectorLayer  # pylint: disable=import-outside-toplevel
    layer = QgsVectorLayer("Point?crs=EPSG:3857", "pts", "memory")
    obstacle = _settings(Qgis.LabelPlacement.AroundPoint, 10, Qgis.RenderUnit.Points)
    obstacle.obstacleSettings().setIsObstacle(True)
    root = QgsRuleBasedLabeling.Rule(None)
    root.appendChild(QgsRuleBasedLabeling.Rule(QgsPalLayerSettings(obstacle)))
    group = QgsRuleBasedLabeling.Rule(None)
    group.setActive(False)
    group.appendChild(QgsRuleBasedLabeling.Rule(
        _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)))
    root.appendChild(group)
    layer.setLabeling(QgsRuleBasedLabeling(root))
    layer.setLabelsEnabled(True)
    assert mc.point_symbols_block_labels(layer) is True
    layer.labeling().rootRule().children()[1].setActive(True)
    assert mc.point_symbols_block_labels(layer) is False


def test_a_failed_frame_image_keeps_the_labels(mc):
    """A label's frame (or callout) the sprite renderer rejects: the label
    is drawn without it, not left out; an icon layer is still left out."""
    exporter = _exporter(mc)
    exporter.diagnostics = DiagnosticCollector()
    exporter.style = {"layers": [
        {"id": "lbl", "type": "symbol", "layout": {
            "text-field": ["get", "q2vt_label"], "icon-image": "frame_1",
            "icon-text-fit": "both", "text-size": 12}, "paint": {"icon-opacity": 0.5,
                                                                "text-color": "#000"}},
        {"id": "pts", "type": "symbol", "layout": {"icon-image": "frame_1"}, "paint": {}},
        {"id": "ok", "type": "symbol", "layout": {"text-field": "a", "icon-image": "m_2"},
         "paint": {}}]}
    exporter._drop_layers_with_failed_images({"frame_1": "too large"})  # pylint: disable=protected-access
    layers = {layer["id"]: layer for layer in exporter.style["layers"]}
    assert set(layers) == {"lbl", "ok"}
    assert layers["lbl"]["layout"] == {"text-field": ["get", "q2vt_label"], "text-size": 12}
    assert layers["lbl"]["paint"] == {"text-color": "#000"}
    assert layers["ok"]["layout"]["icon-image"] == "m_2"
    assert len(exporter.diagnostics.items) == 2


def _unread(settings):
    from q2vt_plugin.src.core.maplibre_converter import TextPropertyExtractor  # pylint: disable=import-error,import-outside-toplevel
    return TextPropertyExtractor.unread_placement_properties(settings)


def test_the_bundled_maplibre_fits_flagged_frames_around_their_shape():
    """The bundle was built with the frame fit patch (tools/maplibre); its
    worker lays out the labels."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(root, "resources", "ml_viewer", "maplibre-gl-worker.mjs"), encoding="utf-8") as handle:
        bundle = handle.read()
    assert "09_label_frames" in bundle.split("\n", 1)[0]
    assert '"q2vt:frame-shape"' in bundle


@pytest.mark.parametrize("height, unit, expected", [
    (1.0, Qgis.RenderUnit.Percentage, 1.2),  # QGIS's default: MapLibre's
    (2.0, Qgis.RenderUnit.Percentage, 2.4),
    (0.8, Qgis.RenderUnit.Percentage, 0.96),
    (18.0, Qgis.RenderUnit.Points, 1.8),
    (18.0 * 25.4 / 72, Qgis.RenderUnit.Millimeters, 1.8),
])
def test_the_line_height_of_the_text_format_is_kept(mc, height, unit, expected):
    """Every label was drawn at 1.2 em a line."""
    text_format = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points).format()
    text_format.setLineHeight(height)
    text_format.setLineHeightUnit(unit)
    assert mc.TextPropertyExtractor.get_text_line_height(text_format) == pytest.approx(expected, abs=1e-3)
    assert not mc.PropertyExtractor.context.diagnostics.items


def test_a_map_unit_line_height_of_screen_text_is_reported(mc):
    text_format = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points).format()
    text_format.setLineHeight(30)
    text_format.setLineHeightUnit(Qgis.RenderUnit.MapUnits)
    assert mc.TextPropertyExtractor.get_text_line_height(text_format) == 1.2
    assert mc.PropertyExtractor.context.diagnostics.by_code("Q2VT_LABEL_APPROXIMATE")


def test_a_taller_line_height_does_not_push_a_label_from_its_point(mc):
    """MapLibre puts half of the line height's extra beyond the outer
    lines, QGIS none: a one-line label above its point would move up."""
    keep = mc.TextPropertyExtractor.keep_first_line
    above = {"text-line-height": 2.4, "text-anchor": "bottom-left", "text-offset": [0.5, -1]}
    keep(above)
    assert above["text-offset"] == pytest.approx([0.5, -0.4])
    below = {"text-line-height": 2.4, "text-anchor": "top",
             "text-offset": ["step", ["zoom"], ["literal", [0, 1]], 14, ["literal", [0, 2]]]}
    keep(below)
    assert below["text-offset"] == ["step", ["zoom"], ["literal", [0, 0.4]], 14, ["literal", [0, 1.4]]]
    around = {"text-line-height": 2.4, "text-anchor": "center", "text-radial-offset": 1,
              "text-variable-anchor": ["bottom", "left", "top"]}
    keep(around)
    assert around["text-variable-anchor-offset"] == ["bottom", [0, -0.4], "left", [1, 0], "top", [0, 0.4]]
    for untouched in ({"text-line-height": 1.2, "text-anchor": "top", "text-offset": [0, 1]},
                      {"text-line-height": 2.4, "text-anchor": "center"}):
        before = dict(untouched)
        keep(untouched)
        assert untouched == before


def test_data_defined_label_properties_nothing_reads_are_named(mc):
    """Only the placement ones were; a data-defined underline or shadow
    colour went without a word. Those of a part the label does not draw
    change nothing in QGIS either."""
    P = QgsPalLayerSettings.Property
    settings = _settings(Qgis.LabelPlacement.OverPoint, 10, Qgis.RenderUnit.Points)
    props = settings.dataDefinedProperties()
    for key in (P.Size, P.Bold, P.BufferDraw, P.Underline, P.ShadowColor, P.ShapeSizeX, P.OffsetXY):
        props.setProperty(key, QgsProperty.fromField("x"))
    settings.setDataDefinedProperties(props)
    unread = mc.TextPropertyExtractor.unread_part_properties
    assert unread(settings) == ["Underline"]  # (OffsetXY: with the placement ones)
    text_format = settings.format()
    shadow = text_format.shadow()
    shadow.setEnabled(True)
    text_format.setShadow(shadow)
    settings.setFormat(text_format)
    assert unread(settings) == ["Underline", "ShadowColor"]
    props = settings.dataDefinedProperties()
    props.setProperty(P.ShapeDraw, QgsProperty.fromField("x"))  # a background for some features
    settings.setDataDefinedProperties(props)
    assert unread(settings) == ["Underline", "ShapeDraw", "ShapeSizeX", "ShadowColor"]


def test_every_unread_label_property_is_a_qgis_one(mc):
    names = [name for part in mc.TextPropertyExtractor.UNREAD_PART_PROPERTIES.values() for name in part]
    newer = {"MaximumDistance", "TabStopDistance"}  # QGIS 3.38+ / 4
    unknown = [name for name in names if not hasattr(QgsPalLayerSettings.Property, name)]
    assert set(unknown) <= newer and len(names) == len(set(names))
