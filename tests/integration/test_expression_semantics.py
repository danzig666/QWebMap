"""Expressions are evaluated with QGIS semantics on the source layer."""

import pytest
from qgis.core import (QgsEditorWidgetSetup, QgsExpression, QgsExpressionContext, QgsExpressionContextUtils,
                       QgsFeature, QgsField, QgsFillSymbol, QgsGeometry, QgsMarkerSymbol,
                       QgsRuleBasedRenderer, QgsVectorFileWriter, QgsPalLayerSettings, QgsProcessingFeedback, QgsProject, QgsProperty,
                       QgsRectangle, QgsSingleSymbolRenderer, QgsSymbolLayer, QgsTextFormat,
                       QgsVectorLayer, QgsVectorLayerSimpleLabeling, QgsCoordinateReferenceSystem,
                       QgsCoordinateTransform)
from qgis.PyQt.QtCore import QVariant

from q2vt_fixtures import reset_project, to_geopackage, zoning_layer

# 100 m x 100 m square in EOV (EPSG:23700) near Budapest.
EOV_SQUARE = "POLYGON((650000 240000, 650100 240000, 650100 240100, 650000 240100, 650000 240000))"


def _export(tmp_path, layer, extent, ellipsoid="NONE"):
    from q2vt_plugin.src.core.rules_flattener import RulesFlattener
    from q2vt_plugin.src.core.rules_exporter import RulesExporter
    from fidelity.diagnostics import DiagnosticCollector
    project = reset_project(layer)
    project.setEllipsoid(ellipsoid)
    diags = DiagnosticCollector()
    rules = RulesFlattener(0, 22, str(tmp_path), QgsProcessingFeedback(), diags).flatten_all_rules()
    utils = tmp_path / "utils"
    utils.mkdir()
    layers, rules = RulesExporter(rules, extent, 0, 22, str(utils), 0, QgsProcessingFeedback(),
                                  diagnostics=diags).export()
    return layers, rules


def _eov_layer(tmp_path):
    layer = QgsVectorLayer("Polygon?crs=EPSG:23700", "eov", "memory")
    layer.dataProvider().addAttributes([QgsField("id", QVariant.Int)])
    layer.updateFields()
    feature = QgsFeature(layer.fields())
    feature.setAttributes([1])
    feature.setGeometry(QgsGeometry.fromWkt(EOV_SQUARE))
    layer.dataProvider().addFeatures([feature])
    return to_geopackage(layer, str(tmp_path / "eov.gpkg"))


def _extent_3857():
    transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:23700"),
                                       QgsCoordinateReferenceSystem("EPSG:3857"),
                                       QgsProject.instance())
    box = transform.transformBoundingBox(QgsGeometry.fromWkt(EOV_SQUARE).boundingBox())
    box.grow(500)
    return box


def _area_label(layer):
    settings = QgsPalLayerSettings()
    settings.fieldName = "round($area)"
    settings.isExpression = True
    settings.setFormat(QgsTextFormat())
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "red"})))


@pytest.mark.parametrize("ellipsoid,expected,tolerance", [
    ("NONE", 10000, 0.5),          # planar in the layer CRS (EOV), like QGIS
    ("EPSG:7019", 10000, 60),      # ellipsoidal (GRS80); EOV scale factor ~0.9999
])
def test_area_labels_use_qgis_measurement(tmp_path, plugin, ellipsoid, expected, tolerance):
    layer = _eov_layer(tmp_path)
    _area_label(layer)
    extent = _extent_3857()
    layers, rules = _export(tmp_path, layer, extent, ellipsoid)
    labels = [l for l, r in zip(layers, rules) if r.get_attr("t") == 1] or \
        [l for l in layers if "q2vt_label" in l.fields().names()]
    values = [float(f["q2vt_label"]) for f in labels[0].getFeatures()]
    # Legacy: planar area of the Web Mercator copy, ~2.2x too large here.
    assert values and abs(values[0] - expected) <= tolerance, values


def _custom_eov():
    """EOV with another false easting: a CRS without an authority code
    (authid() ""), like a .prj QGIS cannot match or a project's own CRS."""
    eov = QgsCoordinateReferenceSystem("EPSG:23700")
    crs = QgsCoordinateReferenceSystem.fromProj(eov.toProj().replace("+x_0=650000", "+x_0=650123"))
    assert crs.isValid() and crs.authid() == ""
    return crs


def _reads_wkt_in_expressions():
    """QGIS 3.44+ (the plugin's minimum) reads a WKT in transform(); 3.34 does not."""
    from qgis.core import QgsExpression, QgsExpressionContext  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.utils.crs_ref import crs_ref  # pylint: disable=import-error,import-outside-toplevel
    value = QgsExpression(f"x(transform(make_point(650000, 240000), '{crs_ref(_custom_eov())}', "
                          "'EPSG:4326'))").evaluate(QgsExpressionContext())
    return value is not None and abs(value) < 180


def test_area_labels_in_a_crs_without_an_authority_code(tmp_path, plugin):
    """A layer in a custom CRS: $area is still measured in it (with an empty
    authid() it was the Web Mercator area, about 2.2 times too large here)."""
    from q2vt_plugin.src.utils.crs_ref import crs_ref  # pylint: disable=import-error
    crs = _custom_eov()
    ref = crs_ref(crs)
    assert ref and "'" not in ref and QgsCoordinateReferenceSystem(ref) == crs
    if not _reads_wkt_in_expressions():
        pytest.skip("this QGIS does not read a WKT in expressions (QGIS 3.44+ does)")
    layer = _eov_layer(tmp_path)
    layer.setCrs(crs)
    _area_label(layer)
    transform = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:3857"), QgsProject.instance())
    extent = transform.transformBoundingBox(QgsGeometry.fromWkt(EOV_SQUARE).boundingBox())
    extent.grow(500)
    layers, rules = _export(tmp_path, layer, extent)
    labels = [l for l, r in zip(layers, rules) if r.get_attr("t") == 1] or \
        [l for l in layers if "q2vt_label" in l.fields().names()]
    values = [float(f["q2vt_label"]) for f in labels[0].getFeatures()]
    assert values and abs(values[0] - 10000) <= 0.5, values


def test_feature_dependent_enabled_filters_features(tmp_path, plugin):
    layer = zoning_layer(path=str(tmp_path / "z.gpkg"))
    symbol = QgsMarkerSymbol.createSimple({"name": "circle", "size": "3"})
    symbol.symbolLayer(0).setDataDefinedProperty(
        QgsSymbolLayer.Property.PropertyLayerEnabled,
        QgsProperty.fromExpression("CASE WHEN \"zone\" = 'K1' THEN 1 WHEN \"zone\" IS NULL THEN NULL ELSE 0 END"))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    layers, _ = _export(tmp_path, layer, QgsRectangle(2119000, 6019000, 2123000, 6023000))
    ids = sorted(f["id"] for f in QgsVectorLayer(layers[0].source()).getFeatures()) \
        if "id" in layers[0].fields().names() else None
    count = layers[0].featureCount()
    # K1 enabled, NULL zone falls back to the static "enabled", K2/Lk disabled.
    assert count == 2, ids


def test_label_show_property_filters_labels(tmp_path, plugin):
    layer = zoning_layer(path=str(tmp_path / "z.gpkg"))
    layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "red"})))
    settings = QgsPalLayerSettings()
    settings.fieldName = "coalesce(\"zone\", 'none')"
    settings.isExpression = True
    settings.setFormat(QgsTextFormat())
    settings.dataDefinedProperties().setProperty(
        QgsPalLayerSettings.Property.Show, QgsProperty.fromExpression("\"zone\" <> 'K2'"))
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    # NULL zone: `NULL <> 'K2'` is NULL -> shown (QGIS default); K2 hidden.
    assert _labels(tmp_path, layer) == ["K1", "Lk", "none"]


def _labels(tmp_path, layer):
    layers, rules = _export(tmp_path, layer, QgsRectangle(2119000, 6019000, 2123000, 6023000))
    label_layer = [l for l, r in zip(layers, rules) if r.get_attr("t") == 1]
    label_layer = label_layer or [l for l in layers if "q2vt_label" in l.fields().names()]
    return sorted(str(f["q2vt_label"]) for f in label_layer[0].getFeatures())


@pytest.mark.parametrize("text", ['"zone"', "CASE WHEN \"zone\" = 'K2' THEN '' ELSE \"zone\" END"])
def test_labels_with_null_or_empty_text_are_left_out(tmp_path, plugin, text):
    """QGIS draws nothing for a NULL or empty label text, not even the
    background shape; MapLibre would draw the shape alone."""
    layer = zoning_layer(path=str(tmp_path / "z.gpkg"))
    layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "red"})))
    settings = QgsPalLayerSettings()
    settings.fieldName = text
    settings.isExpression = text != '"zone"'
    if not settings.isExpression:
        settings.fieldName = "zone"
    text_format = QgsTextFormat()
    background = text_format.background()
    background.setEnabled(True)
    text_format.setBackground(background)
    settings.setFormat(text_format)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    expected = ["K1", "K2", "Lk"] if not settings.isExpression else ["K1", "Lk"]
    assert _labels(tmp_path, layer) == expected


def test_a_value_a_numeric_property_cannot_hold_keeps_its_label(tmp_path, plugin):
    """A label rotation read from a text field: QGIS draws the labels whose
    value is not a number unrotated. The export wrote the rotation into a
    numeric field, and the writer dropped every such feature (half the
    labels of a layer were missing)."""
    layer = QgsVectorLayer("Point?crs=EPSG:3857", "points", "memory")
    layer.dataProvider().addAttributes([QgsField("angle", QVariant.String), QgsField("name", QVariant.String)])
    layer.updateFields()
    for i, (angle, name) in enumerate((("30", "a"), ("north", "b"), ("", "c"), ("-15.5", "d"))):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([angle, name])
        feature.setGeometry(QgsGeometry.fromWkt(f"POINT({2120000 + 100 * i} 6020000)"))
        layer.dataProvider().addFeature(feature)
    layer = to_geopackage(layer, str(tmp_path / "r.gpkg"))
    layer.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "circle", "size": "2"})))
    settings = QgsPalLayerSettings()
    settings.fieldName = "name"
    settings.setFormat(QgsTextFormat())
    settings.dataDefinedProperties().setProperty(
        QgsPalLayerSettings.Property.LabelRotation, QgsProperty.fromField("angle"))
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    layers, rules = _export(tmp_path, layer, QgsRectangle(2119000, 6019000, 2123000, 6023000))
    labels = [l for l, r in zip(layers, rules) if r.get_attr("t") == 1]
    assert sorted(str(f["q2vt_label"]) for f in labels[0].getFeatures()) == ["a", "b", "c", "d"]


def test_an_expression_failing_on_one_feature_does_not_drop_the_layer(tmp_path, plugin):
    """Text in a field a numeric expression reads: QGIS skips the failing
    value (default size, no match, no label) and draws the rest; the
    export used to abort the whole rule."""
    layer = QgsVectorLayer("Point?crs=EPSG:3857", "points", "memory")
    layer.dataProvider().addAttributes([QgsField("size", QVariant.String), QgsField("name", QVariant.String)])
    layer.updateFields()
    for i, (size, name) in enumerate((("3", "a"), ("not a number", "b"), ("5", "c"))):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([size, name])
        feature.setGeometry(QgsGeometry.fromWkt(f"POINT({2120000 + 100 * i} 6020000)"))
        layer.dataProvider().addFeature(feature)
    layer = to_geopackage(layer, str(tmp_path / "p.gpkg"))
    symbol = QgsMarkerSymbol.createSimple({"name": "circle", "size": "2"})
    symbol.symbolLayer(0).setDataDefinedProperty(
        QgsSymbolLayer.Property.PropertySize, QgsProperty.fromExpression('1.3 * "size"'))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    settings = QgsPalLayerSettings()
    settings.fieldName = "\"name\" || ' ' || (\"size\" * 2)"
    settings.isExpression = True
    settings.setFormat(QgsTextFormat())
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    layers, rules = _export(tmp_path, layer, QgsRectangle(2119000, 6019000, 2123000, 6023000))
    symbols = [l for l, r in zip(layers, rules) if r.get_attr("t") == 0]
    field = next(name for name in symbols[0].fields().names() if name.startswith("q2vt_property_size"))
    values = [f[field] for f in symbols[0].getFeatures()]
    sizes = sorted(v for v in values if isinstance(v, float))
    # The failing feature keeps the symbol's own size (the style's default).
    assert len(values) == 3 and sizes == pytest.approx([3.9, 6.5]), values
    labels = [l for l, r in zip(layers, rules) if r.get_attr("t") == 1]
    assert sorted(str(f["q2vt_label"]) for f in labels[0].getFeatures()) == ["a 6", "c 10"]


# -- $id, represent_value() ---------------------------------------------------

def _labelled(layer, expression):
    layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "red"})))
    settings = QgsPalLayerSettings()
    settings.fieldName, settings.isExpression = expression, True
    settings.setFormat(QgsTextFormat())
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    return layer


def _zones(tmp_path, source):
    """The zoning squares with ids that are not 1..n: a GeoPackage whose
    first feature was deleted, a shapefile (from 0), or unsaved edits."""
    layer = zoning_layer(path=str(tmp_path / "z.gpkg"))
    if source == "shapefile":
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "ESRI Shapefile"
        QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(tmp_path / "z.shp"),
                                                  QgsProject.instance().transformContext(), options)
        return QgsVectorLayer(str(tmp_path / "z.shp"), "z", "ogr")
    layer.startEditing()
    layer.deleteFeature(1)
    if source == "gpkg":
        assert layer.commitChanges()
    return layer


@pytest.mark.parametrize("source", ["gpkg", "shapefile", "unsaved"])
@pytest.mark.parametrize("name", ["$id", "@id"])
def test_feature_ids_are_those_of_the_source(tmp_path, plugin, source, name):
    """The export's copies number their features anew: a rule "$id = 2" drew
    another feature and labels showed the copy's ids."""
    layer = _labelled(_zones(tmp_path, source), f"\"id\" || ':' || {name} || ' $id'")
    root = QgsRuleBasedRenderer.Rule(None)
    root.appendChild(QgsRuleBasedRenderer.Rule(QgsFillSymbol.createSimple({"color": "red"}),
                                               filterExp=f"{name} = 2"))
    layer.setRenderer(QgsRuleBasedRenderer(root))
    try:
        ids = {f["id"]: f.id() for f in layer.getFeatures()}
        two = QgsGeometry(next(f for f in layer.getFeatures() if f.id() == 2).geometry())
        layers, _rules = _export(tmp_path, layer, QgsRectangle(2119000, 6019000, 2123000, 6023000))
        labels = [[f["q2vt_label"] for f in out.getFeatures()] for out in layers if "q2vt_label" in out.fields().names()]
        fills = [[f.geometry() for f in out.getFeatures()] for out in layers if "q2vt_label" not in out.fields().names()]
        # (QGIS labels only what the renderer draws.)
        assert labels == [[f"{key}:2 $id" for key, fid in ids.items() if fid == 2]]
        assert [len(drawn) for drawn in fills] == [1]
        assert two.boundingBox().buffered(1).contains(fills[0][0].boundingBox())
        assert not any("source_id" in name for out in layers for name in out.fields().names())
    finally:
        if layer.isEditable():
            layer.rollBack()


def test_enabled_by_the_feature_id_filters_features(tmp_path, plugin):
    """"Enable symbol layer" of "$id = 2": no column and no variable is
    read, so it was taken for a constant and every feature drawn."""
    layer = zoning_layer(path=str(tmp_path / "z.gpkg"))
    symbol = QgsMarkerSymbol.createSimple({"name": "circle", "size": "3"})
    symbol.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.PropertyLayerEnabled,
                                                 QgsProperty.fromExpression("$id = 2"))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    layers, _ = _export(tmp_path, layer, QgsRectangle(2119000, 6019000, 2123000, 6023000))
    assert [out.featureCount() for out in layers] == [1]


@pytest.mark.parametrize("expression, expected", [
    ("$id", "S"), ("@id + 1", "S + 1"), ("$ID", "S"),
    ("'$id' || \"$id\" || $id", "'$id' || \"$id\" || S"),
    ("$id -- the $id\n + 1", "S -- the $id\n + 1"),
    ("@identity + $idx", "@identity + $idx"),
    ("aggregate('a', 'sum', $id, $id > (1)) + $id", "aggregate('a', 'sum', $id, $id > (1)) + S"),
    ("my_aggregate($id)", "my_aggregate(S)"),
])
def test_only_the_features_own_id_is_replaced(expression, expected):
    from fidelity.qgis_expr import bind_feature_id
    assert bind_feature_id(expression, "S") == expected


@pytest.mark.parametrize("call", ["represent_value(\"zone\")", "represent_value(\"zone\", 'zone')"])
def test_represent_value_writes_the_descriptions(tmp_path, plugin, call):
    """The export's copies have no form settings: labels showed the stored
    code instead of the value map's description."""
    layer = _labelled(zoning_layer(path=str(tmp_path / "z.gpkg")), f"\"id\" || ' ' || coalesce({call}, '-')")
    layer.setEditorWidgetSetup(layer.fields().indexOf("zone"), QgsEditorWidgetSetup(
        "ValueMap", {"map": [{"Kertváros": "K1"}, {"O'Neil's": "K2"}]}))
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    expression, expected = QgsExpression(layer.labeling().settings().fieldName), []
    for feature in layer.getFeatures():
        context.setFeature(feature)
        expected.append(expression.evaluate(context))
    assert "A Kertváros" in expected and "B O'Neil's" in expected
    assert _labels(tmp_path, layer) == sorted(expected)


def test_represent_value_of_too_many_values_is_reported(tmp_path, plugin, monkeypatch):
    from q2vt_plugin.src.core.rules_exporter import RulesExporter
    from q2vt_plugin.src.core.rules_flattener import RulesFlattener
    from fidelity.diagnostics import DiagnosticCollector
    monkeypatch.setattr(RulesExporter, "_MAX_REPRESENTED", 2)
    layer = _labelled(zoning_layer(path=str(tmp_path / "z.gpkg")), "represent_value(\"zone\")")
    layer.setEditorWidgetSetup(layer.fields().indexOf("zone"),
                               QgsEditorWidgetSetup("ValueMap", {"map": [{"Kertváros": "K1"}]}))
    reset_project(layer)
    diags = DiagnosticCollector()
    rules = RulesFlattener(0, 22, str(tmp_path), QgsProcessingFeedback(), diags).flatten_all_rules()
    (tmp_path / "utils").mkdir()
    RulesExporter(rules, QgsRectangle(2119000, 6019000, 2123000, 6023000), 0, 22, str(tmp_path / "utils"), 0,
                  QgsProcessingFeedback(), diagnostics=diags).export()
    assert any("represent_value" in d.message for d in diags.items)
