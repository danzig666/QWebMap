"""Label backgrounds drawn with their whole fill symbol, and wide text
buffers drawn as the rounded box QGIS's wide buffer becomes (a MapLibre halo
wider than about 1/4 em fills each glyph's box)."""

import json

import pytest
from qgis.core import (Qgis, QgsFillSymbol, QgsMarkerSymbol, QgsPalLayerSettings, QgsProperty, QgsRenderContext,
                       QgsSimpleLineSymbolLayer, QgsTextBackgroundSettings, QgsTextBufferSettings,
                       QgsTextFormat, QgsTextRenderer)
from qgis.PyQt.QtCore import QPointF, QSizeF
from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter

from fidelity.diagnostics import DiagnosticCollector


@pytest.fixture
def mc(plugin):
    from q2vt_plugin.src.core import maplibre_converter as module  # pylint: disable=import-error
    module.PropertyExtractor.context = module.ConversionContext(DiagnosticCollector())
    module.PropertyExtractor.context.reference_zoom = 0.0
    return module


def _exporter(mc):
    exporter = mc.QgisMapLibreStyleExporter.__new__(mc.QgisMapLibreStyleExporter)
    exporter.pattern_images, exporter.marker_counter, exporter.maxzoom = {}, 0, 16
    exporter.profile = mc.ExportProfile()
    exporter.context = mc.PropertyExtractor.context
    return exporter


def _rectangle(symbol=None):
    frame = QgsTextBackgroundSettings()
    frame.setEnabled(True)
    frame.setType(QgsTextBackgroundSettings.ShapeType.ShapeRectangle)
    frame.setSizeType(QgsTextBackgroundSettings.SizeType.SizeBuffer)
    frame.setSize(QSizeF(1, 1))
    frame.setSizeUnit(Qgis.RenderUnit.Millimeters)
    if symbol is not None:
        frame.setFillSymbol(symbol)
    return frame


def _colours(image):
    return {image.getpixel((x, y))[:3] for x in range(image.width) for y in range(image.height)
            if image.getpixel((x, y))[3] > 200}


def test_a_background_is_drawn_with_all_layers_of_its_fill_symbol(mc):
    """Black fill, white outline and a second, red outline layer: the red
    outline was lost (only fillColor() and strokeColor() were drawn)."""
    exporter = _exporter(mc)
    symbol = QgsFillSymbol.createSimple({"color": "0,0,0,255", "outline_color": "255,255,255,255",
                                         "outline_width": "0.5"})
    symbol.appendSymbolLayer(QgsSimpleLineSymbolLayer(QColor(255, 0, 0), 0.6))
    name = exporter._background_image(_rectangle(symbol))  # pylint: disable=protected-access
    images = exporter.pattern_images[name]
    for image in (images.img_1x, images.img_2x):
        reds = [c for c in _colours(image) if c[0] > 200 and c[1] < 80 and c[2] < 80]
        assert reds, "the second layer's red outline is drawn"
        assert (0, 0, 0) in _colours(image)                   # the fill
    # The image and its stretch zones are those of the plain frame.
    plain = exporter._background_image(_rectangle(QgsFillSymbol.createSimple(  # pylint: disable=protected-access
        {"color": "0,0,0,255", "outline_color": "255,255,255,255", "outline_width": "0.5"})))
    assert exporter.pattern_images[plain].img_1x.size == images.img_1x.size
    assert exporter.pattern_images[plain].metadata == images.metadata


def test_a_plain_fill_background_keeps_its_exact_frame(mc):
    """One simple fill layer: drawn from its colours as before (no QGIS render)."""
    exporter = _exporter(mc)
    frame = _rectangle(QgsFillSymbol.createSimple({"color": "0,0,255,255", "outline_color": "255,0,0,255",
                                                   "outline_width": "0.3"}))
    assert exporter._background_fill_symbol(frame, 1.0) is None  # pylint: disable=protected-access
    frame.fillSymbol().appendSymbolLayer(QgsSimpleLineSymbolLayer(QColor(0, 255, 0), 0.3))
    assert exporter._background_fill_symbol(frame, 1.0) is not None  # pylint: disable=protected-access


def _label(text_size=10.0, buffer_mm=2.0, unit=Qgis.RenderUnit.Millimeters):
    settings = QgsPalLayerSettings()
    text_format = QgsTextFormat()
    text_format.setSize(text_size)
    text_format.setSizeUnit(Qgis.RenderUnit.Points)
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(buffer_mm)
    buffer.setSizeUnit(unit)
    buffer.setColor(QColor(255, 255, 0))
    buffer.setOpacity(0.8)
    text_format.setBuffer(buffer)
    settings.setFormat(text_format)
    return settings


def test_a_wide_buffer_becomes_a_rounded_box_behind_the_text(mc):
    exporter = _exporter(mc)
    settings = _label()                                       # 2 mm on 10 pt: reach 0.29 em
    frame = exporter._wide_buffer_background(settings.format(), settings, {})  # pylint: disable=protected-access
    assert frame is not None and frame.enabled()
    em = 10.0 * 25.4 / 72                                     # 10 pt in mm
    assert frame.size().width() == pytest.approx(1.0)        # half the buffer: its reach
    assert frame.size().height() == pytest.approx(1.0 - 0.225 * em)
    assert frame.radii().width() == pytest.approx(1.0)
    assert frame.offset().y() == pytest.approx(-0.175 * em)
    assert frame.fillColor() == QColor(255, 255, 0) and frame.opacity() == pytest.approx(0.8)
    # Fitted to the text like a "buffer" background, the halo off.
    layer_def = {"id": "l", "minzoom": 0, "maxzoom": 24, "layout": {"text-size": 13.3, "text-line-height": 1.2},
                 "paint": {}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)  # pylint: disable=protected-access
    assert layer_def["layout"]["icon-text-fit"] == "both"
    assert layer_def["layout"]["icon-image"].startswith("frame_")


@pytest.mark.parametrize("change", ["narrow", "background", "data-defined", "line", "shadow", "percent"])
def test_buffers_a_halo_draws_stay_halos(mc, change):
    exporter = _exporter(mc)
    settings, layout = _label(), {}
    if change == "narrow":
        settings = _label(buffer_mm=1.0)                      # reach 0.14 em
    elif change == "background":
        text_format = settings.format()
        text_format.setBackground(_rectangle())
        settings.setFormat(text_format)
    elif change == "data-defined":
        settings.dataDefinedProperties().setProperty(QgsPalLayerSettings.Property.BufferSize,
                                                     QgsProperty.fromExpression('"w"'))
    elif change == "line":
        layout = {"symbol-placement": "line"}
    elif change == "shadow":
        text_format = settings.format()
        shadow = text_format.shadow()
        shadow.setEnabled(True)
        text_format.setShadow(shadow)
        settings.setFormat(text_format)
    elif change == "percent":
        settings = _label(buffer_mm=30, unit=Qgis.RenderUnit.Percentage)  # reach 0.15 em
    assert exporter._wide_buffer_background(settings.format(), settings, layout) is None  # pylint: disable=protected-access
    if change == "percent":
        wide = _label(buffer_mm=60, unit=Qgis.RenderUnit.Percentage)      # reach 0.3 em
        assert exporter._wide_buffer_background(wide.format(), wide, {}) is not None  # pylint: disable=protected-access


def _red_box(text, size_pt, fmt_extra):
    image = QImage(500, 260, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    context = QgsRenderContext.fromQPainter(painter)
    context.setScaleFactor(96 / 25.4)
    text_format = QgsTextFormat()
    text_format.setFont(QFont("Noto Sans"))
    text_format.setSize(size_pt)
    text_format.setColor(QColor("black"))
    fmt_extra(text_format)
    QgsTextRenderer.drawText(QPointF(120, 160), 0, Qgis.TextHorizontalAlignment.Left, [text], context, text_format)
    painter.end()
    xs, ys = [], []
    for y in range(image.height()):
        for x in range(image.width()):
            colour = QColor(image.pixel(x, y))
            if colour.red() > 200 and colour.green() < 120:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


@pytest.mark.parametrize("text, size_pt, buffer_mm", [("Budapest", 10, 2.0), ("Hálás", 12, 3.0),
                                                      ("Gyöngyös", 9, 2.5)])
def test_the_box_covers_what_the_qgis_buffer_covers(mc, text, size_pt, buffer_mm):
    """QGIS draws the wide buffer and the box made of it about the same
    size and place (within 3 px each side)."""
    exporter = _exporter(mc)
    settings = _label(size_pt, buffer_mm)
    frame = exporter._wide_buffer_background(settings.format(), settings, {})  # pylint: disable=protected-access
    frame.setFillColor(QColor(255, 0, 0))
    frame.setOpacity(1.0)

    def buffer(text_format):
        settings_buffer = QgsTextBufferSettings()
        settings_buffer.setEnabled(True)
        settings_buffer.setSize(buffer_mm)
        settings_buffer.setColor(QColor(255, 0, 0))
        text_format.setBuffer(settings_buffer)

    def box(text_format):
        text_format.setBackground(frame)
    expected, drawn = _red_box(text, size_pt, buffer), _red_box(text, size_pt, box)
    assert all(abs(a - b) <= 3 for a, b in zip(expected, drawn)), (expected, drawn)


def _marker_background(size, unit=Qgis.RenderUnit.Millimeters, fixed=False, svg=None):
    """A road shield: a marker symbol (or SVG) behind the text."""
    kinds = QgsTextBackgroundSettings
    frame = QgsTextBackgroundSettings()
    frame.setEnabled(True)
    frame.setType(kinds.ShapeType.ShapeSVG if svg else kinds.ShapeType.ShapeMarkerSymbol)
    frame.setSizeType(kinds.SizeType.SizeFixed if fixed else kinds.SizeType.SizeBuffer)
    frame.setSize(QSizeF(size, 0))  # (QGIS reads the width only)
    frame.setSizeUnit(unit)
    if svg:
        frame.setSvgFile(svg)
        frame.setFillColor(QColor(255, 220, 0))
    else:
        frame.setMarkerSymbol(QgsMarkerSymbol.createSimple(
            {"name": "circle", "color": "255,220,0,255", "outline_color": "0,0,0,255", "outline_width": "0.4",
             "size": "4"}))
    return frame


def _framed(exporter, frame, text_unit=Qgis.RenderUnit.Points, text_size=10.0, zooms=(0, 24)):
    settings = QgsPalLayerSettings()
    text_format = QgsTextFormat()
    text_format.setSize(text_size)
    text_format.setSizeUnit(text_unit)
    text_format.setBackground(frame)
    settings.setFormat(text_format)
    from q2vt_plugin.src.core.maplibre_converter import TextPropertyExtractor  # pylint: disable=import-error,import-outside-toplevel
    layer_def = {"id": "l", "minzoom": zooms[0], "maxzoom": zooms[1], "paint": {}, "layout": {
        "text-field": ["get", "q2vt_label"], "text-line-height": 1.2,
        "text-size": TextPropertyExtractor.get_text_size(text_format, settings, 0)}}
    exporter._apply_icon_from_background(layer_def, frame, "s", settings)  # pylint: disable=protected-access
    return layer_def


def _images(value):
    if isinstance(value, str):
        return [value] if value.startswith("frame_") else []
    return [name for item in value for name in _images(item)] if isinstance(value, list) else []


def test_a_fixed_marker_background_has_the_size_of_the_background(mc):
    """A 10 mm shield whose symbol is 4 mm large was drawn 4 mm large (and
    was hidden where another label's icon was)."""
    exporter = _exporter(mc)
    layout = _framed(exporter, _marker_background(10, fixed=True))["layout"]
    image = exporter.pattern_images[layout["icon-image"]]
    size = 10 * 96 / 25.4
    assert image.img_1x.width == pytest.approx(size + 0.4 * 96 / 25.4, abs=3)  # its outline reaches out
    assert image.img_2x.width == 2 * image.img_1x.width
    left, top, right, bottom = image.metadata["content"]
    assert (right - left, bottom - top) == pytest.approx((size, size), abs=1e-3)
    assert "icon-text-fit" not in layout and layout["icon-allow-overlap"] is True


def test_a_marker_buffer_background_grows_with_its_text_unstretched(mc):
    """Fitted to the text's box it became an ellipse; QGIS adds the buffer
    to the longer side and keeps the symbol's proportions."""
    exporter = _exporter(mc)
    layer = _framed(exporter, _marker_background(1))
    layout, buffer = layer["layout"], 96 / 25.4
    assert layout["icon-text-fit"] == "both" and layer["metadata"]["q2vt:frame-shape"] == "square"
    top, right, bottom, left = layout["icon-text-fit-padding"]
    assert (right, left) == pytest.approx((buffer, buffer), abs=1e-3)
    assert top + bottom == pytest.approx(2 * buffer, abs=1e-3)  # centred on QGIS's text box
    # Drawn about as large as it is shown: an image per length of text.
    names = _images(layout["icon-image"])
    assert layout["icon-image"][:2] == ["step", ["length", ["to-string", ["get", "q2vt_label"]]]]
    widths = [exporter.pattern_images[name].img_1x.width for name in names]
    assert len(names) >= 3 and widths == sorted(widths) and widths[-1] > 3 * widths[0], widths


@pytest.mark.parametrize("fixed", [True, False])
def test_a_map_unit_marker_background_grows_with_the_map(mc, fixed):
    exporter = _exporter(mc)
    frame = _marker_background(30, Qgis.RenderUnit.MapUnits, fixed)
    layout = _framed(exporter, frame, zooms=(12, 18))["layout"]
    per_unit = 512 / 40075016.68557849
    if fixed:
        for zoom in (13.5, 17.5):
            step = layout["icon-image"]
            name = step[2]
            for stop, image in zip(step[3::2], step[4::2]):
                name = image if zoom >= stop else name
            left, _, right, _ = exporter.pattern_images[name].metadata["content"]
            drawn = (right - left) * mc.ex.evaluate_zoom_curve(layout["icon-size"], zoom)
            assert drawn == pytest.approx(30 * per_unit * 2 ** zoom, rel=0.02)
    else:
        padding = layout["icon-text-fit-padding"]
        assert padding[:2] == ["step", ["zoom"]]
        last = padding[-1][1]
        assert last[1] == pytest.approx(30 * per_unit * 2 ** 17.5, rel=0.01)


def test_a_marker_background_of_map_unit_text_has_a_layer_per_zoom(mc):
    exporter = _exporter(mc)
    layer = _framed(exporter, _marker_background(1), Qgis.RenderUnit.MapUnits, 40, zooms=(14, 17))
    layers = exporter._line_label_zoom_split(layer)  # pylint: disable=protected-access
    assert len(layers) == 3 and all("_q2vt_frame" not in part for part in layers)
    first, last = (exporter.pattern_images[_images(part["layout"]["icon-image"])[0]].img_1x.width
                   for part in (layers[0], layers[-1]))
    assert last > 1.5 * first


def test_an_svg_background_keeps_its_colours(mc, tmp_path):
    path = tmp_path / "shield.svg"
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10">'
                    '<rect x="0" y="0" width="10" height="10" fill="param(fill)"/></svg>', encoding="utf-8")
    exporter = _exporter(mc)
    layout = _framed(exporter, _marker_background(8, fixed=True, svg=str(path)))["layout"]
    assert (255, 220, 0) in _colours(exporter.pattern_images[layout["icon-image"]].img_1x)


def test_a_missing_frame_colour_keeps_the_other_ones(mc, monkeypatch):
    """Data-defined fill and stroke, one NULL: the static frame (both
    colours) was drawn for the feature."""
    exporter = _exporter(mc)
    settings = QgsPalLayerSettings()
    props = settings.dataDefinedProperties()
    props.setProperty(QgsPalLayerSettings.Property.ShapeFillColor, QgsProperty.fromField("q2vt_f"))
    props.setProperty(QgsPalLayerSettings.Property.ShapeStrokeColor, QgsProperty.fromField("q2vt_s"))
    settings.setDataDefinedProperties(props)
    monkeypatch.setattr(exporter, "_distinct_values",
                        lambda _source, _fields: [("#FF0000FF", None), (None, None)], raising=False)
    frame = _rectangle(QgsFillSymbol.createSimple({"color": "0,0,255,255", "outline_color": "0,255,0,255",
                                                   "outline_width": "1"}))
    image = exporter._frame_variants(frame, settings, "base", "source")  # pylint: disable=protected-access
    assert image[0] == "match" and image[2] == "#FF0000FF|" and len(image) == 5, image
    drawn = _colours(exporter.pattern_images[image[3]].img_1x)
    assert (255, 0, 0) in drawn and (0, 255, 0) in drawn, drawn


def _properties(settings, **expressions):
    props = settings.dataDefinedProperties()
    for name, expression in expressions.items():
        props.setProperty(getattr(QgsPalLayerSettings.Property, name), QgsProperty.fromExpression(expression))
    settings.setDataDefinedProperties(props)
    return settings


def test_text_opacity_leaves_the_buffer_as_it_is(mc):
    """QGIS fades the letters only and its buffer shows through them; the
    web faded both."""
    fade = mc.QgisMapLibreStyleExporter._fade_text_only  # pylint: disable=protected-access

    def layer(**paint):
        return {"layout": {"text-field": ["get", "t"]}, "paint": {
            "text-color": "rgba(0, 0, 0, 1.0)", "text-opacity": 0.5, "text-halo-color": "rgba(255, 128, 0, 1.0)",
            "text-halo-width": 2, **paint}}
    drawn = layer()
    assert fade(drawn) == 0.5
    assert drawn["paint"]["text-opacity"] == 1 and drawn["paint"]["text-halo-color"] == "rgba(255, 128, 0, 1.0)"
    assert drawn["paint"]["text-color"] == "rgba(128, 64, 0, 1.0)"
    # Half a buffer under half a text: 0.75 opaque.
    half = layer(**{"text-halo-color": "rgba(255, 128, 0, 0.5)"})
    fade(half)
    assert half["paint"]["text-color"] == "rgba(85, 43, 0, 0.75)"
    # Data-defined: the same mix as an expression; an HTML label's sections too.
    rich = layer(**{"text-opacity": ["/", ["get", "o"], 100]})
    rich["layout"]["text-field"] = ["format", ["get", "a"], {"text-color": ["to-color", ["get", "c"]]}]
    fade(rich)
    assert rich["paint"]["text-color"][0] == "let" and rich["paint"]["text-opacity"] == 1
    assert rich["layout"]["text-field"][2]["text-color"][0] == "let"
    # No buffer drawn, or an opaque text: unchanged.
    for paint in ({"text-halo-width": 0}, {"text-opacity": 1}):
        plain = layer(**paint)
        before = json.loads(json.dumps(plain))
        assert fade(plain) == 1 and plain == before


def test_a_data_defined_buffer_switch_and_opacity(mc):
    """Draw buffer and buffer opacity per feature were ignored."""
    extract = mc.TextPropertyExtractor
    settings = _properties(_label(buffer_mm=1.0), BufferDraw='"q2vt_d"', BufferOpacity='"q2vt_o"')
    halo = extract.get_text_halo_color(settings.format(), settings)
    alpha = halo[-1][-1][-1]
    assert alpha[0] == "case" and "q2vt_d" in str(alpha[1]) and "q2vt_o" in str(alpha[2]) and alpha[3] == 0
    # A buffer drawn only for some features, off by default: it has a width.
    text_format = settings.format()
    buffer = text_format.buffer()
    buffer.setEnabled(False)
    text_format.setBuffer(buffer)
    settings.setFormat(text_format)
    assert extract.get_text_halo_width(text_format, settings) == pytest.approx(0.5 * 96 / 25.4, abs=1e-3)
    plain = QgsPalLayerSettings()
    plain.setFormat(text_format)
    assert extract.get_text_halo_width(text_format, plain) == 0
    assert extract.get_text_halo_color(text_format, plain) == "rgba(255, 255, 255, 0)"


def test_a_data_defined_buffer_size_in_percent(mc):
    """The static percentage was drawn for every feature."""
    settings = _properties(_label(buffer_mm=20, unit=Qgis.RenderUnit.Percentage), BufferSize='"q2vt_w"')
    width = mc.TextPropertyExtractor.get_text_halo_width(settings.format(), settings)
    # Half of it, as the static size: 0.5 % of the text size per percent.
    assert mc.ex.referenced_fields(width) == {"q2vt_w"} and str(width).endswith(", 0.005]]"), width
