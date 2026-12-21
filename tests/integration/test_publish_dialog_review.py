"""Publish window behaviours from the bug and usability review: closing with
settings that cannot be saved asks first; Cancel in the import question
imports nothing; the layer list follows the project; the basemap's settings
are off without a basemap; the layer extent mode without its layer is the
map view (and asks before the export like it)."""

import copy
import os
import json
import time

from qgis.core import QgsProject, QgsRectangle
from qgis.PyQt.QtCore import QCoreApplication, Qt
from qgis.PyQt.QtWidgets import QMessageBox

from q2vt_fixtures import reset_project


def _dialog(plugin, monkeypatch, tmp_path):  # pylint: disable=unused-argument
    import os  # pylint: disable=import-outside-toplevel
    import sys  # pylint: disable=import-outside-toplevel
    for name in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: None)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from test_publishing_pipeline import _parcels  # pylint: disable=import-error,import-outside-toplevel
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    project.setFileName(str(tmp_path / "terv.qgz"))
    from q2vt_plugin.src.gui.publish_dialog import PublishDialog  # pylint: disable=import-error
    return PublishDialog(iface=None), parcels


def _settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)


def test_closing_with_settings_that_cannot_be_saved_asks(plugin, monkeypatch, tmp_path):
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.show()
    dialog.e_min_zoom.setValue(dialog.e_max_zoom.value())
    dialog.e_title.setText("")                      # a title is needed: cannot be saved
    asked = []

    def answer(button):
        def ask(*args, **_kwargs):
            asked.append(args[1])
            return button
        monkeypatch.setattr(QMessageBox, "question", ask)
    answer(QMessageBox.StandardButton.No)
    dialog.close()
    assert asked == ["Close without saving?"] and dialog.isVisible()   # back to the settings
    answer(QMessageBox.StandardButton.Yes)
    dialog.close()
    assert len(asked) == 2 and not dialog.isVisible()


def test_cancel_in_the_import_question_imports_nothing(plugin, monkeypatch, tmp_path):
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    path = tmp_path / "s.q2vt.json"
    dialog.e_title.setText("Fájlból")
    dialog.export_settings_file(str(path))
    assert json.loads(path.read_text(encoding="utf-8"))
    dialog.e_title.setText("Ez marad")
    for button in (QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Escape):
        monkeypatch.setattr(QMessageBox, "question", lambda *a, _b=button, **k: _b)
        assert not dialog.import_settings_file(str(path))
        assert dialog.e_title.text() == "Ez marad"
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    assert dialog.import_settings_file(str(path)) is not False
    assert dialog.e_title.text() == "Fájlból"
    dialog.close()


def test_the_layer_list_follows_the_project(plugin, monkeypatch, tmp_path):
    from test_publishing_pipeline import _parcels  # pylint: disable=import-error,import-outside-toplevel
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)

    def names():
        return sorted(item.text(0) for item in dialog._tree_items())  # pylint: disable=protected-access
    before = names()
    other = _parcels(str(tmp_path / "other.gpkg"))
    other.setName("Új réteg")
    QgsProject.instance().addMapLayer(other)
    _settle()
    assert names() == sorted(before + ["Új réteg"])
    QgsProject.instance().removeMapLayer(other.id())
    _settle()
    assert names() == before
    parcels.setName("Átnevezve")
    QgsProject.instance().layerTreeRoot().findLayer(parcels.id()).setName("Átnevezve")
    _settle()
    assert "Átnevezve" in names()
    dialog.close()


def test_basemap_settings_are_off_without_a_basemap(plugin, monkeypatch, tmp_path):
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.b_kind.setCurrentIndex(dialog.b_kind.findData("protomaps"))
    assert dialog.b_max.isEnabled() and dialog.b_source.isEnabled()
    def initial():
        return [dialog.b_initial.itemData(i) for i in range(dialog.b_initial.count())]
    assert any(data in dialog.b_flavors for data in initial())  # its styles can be the first shown
    dialog.b_kind.setCurrentIndex(dialog.b_kind.findData("none"))
    assert not dialog.b_max.isEnabled() and not dialog.b_source.isEnabled()
    assert not any(box.isEnabled() for box in dialog.b_flavors.values())
    assert "none" in initial() and not any(data in dialog.b_flavors for data in initial())
    dialog.close()


def test_the_layer_extent_mode_without_its_layer_is_the_map_view(plugin, monkeypatch, tmp_path):
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    view = dialog.profile.view
    view.extent_mode, view.extent_layer = "layer", parcels.id()
    assert not dialog._extent_is_canvas()  # pylint: disable=protected-access
    QgsProject.instance().removeMapLayer(parcels.id())
    assert dialog._extent_is_canvas()  # pylint: disable=protected-access
    view.extent_layer = ""
    assert dialog._extent_is_canvas()  # pylint: disable=protected-access
    view.extent_mode = "fixed"
    assert not dialog._extent_is_canvas()  # pylint: disable=protected-access
    dialog.close()


def test_choosing_the_map_view_again_asks_again(plugin, monkeypatch, tmp_path):
    """After “Don't ask again”, choosing “Current map view” in the list again
    brings the question before the export back."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.profile.view.confirm_canvas_extent = False
    index = dialog.e_extent_mode.findData("canvas")
    dialog.e_extent_mode.setCurrentIndex(index)
    assert not dialog.profile.view.confirm_canvas_extent   # (set by the program: unchanged)
    dialog.e_extent_mode.activated.emit(index)             # chosen by the user
    assert dialog.profile.view.confirm_canvas_extent
    dialog.close()


def test_a_world_layer_extent_is_cut_to_web_mercator(plugin, monkeypatch, tmp_path):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer  # pylint: disable=import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    world = QgsVectorLayer("Polygon?crs=EPSG:4326", "Világ", "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("POLYGON((-180 -90, 180 -90, 180 90, -180 90, -180 -90))"))
    world.dataProvider().addFeatures([feature])
    world.updateExtents()
    x0, y0, x1, y1 = dialog._layer_extent_3857(world)  # pylint: disable=protected-access
    half = 20037508.342789244
    assert -half - 1 <= x0 < x1 <= half + 1 and -half - 1 <= y0 < y1 <= half + 1
    assert y1 > 0.99 * half                              # not cut short either
    dialog.close()


def test_local_only_shows_no_upload_fields_cost_or_approval(plugin, monkeypatch, tmp_path):
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.show()
    dialog.d_kind.setCurrentIndex(dialog.d_kind.findData("r2"))
    assert not dialog.d_bucket.isHidden() and not dialog.d_public.isHidden() and not dialog.d_test.isHidden()
    dialog.refresh_review()
    assert "Cost:" in dialog.review.toPlainText() and not dialog.approve.isHidden()
    dialog.d_kind.setCurrentIndex(dialog.d_kind.findData("local"))
    assert all(w.isHidden() for w in (dialog.d_bucket, dialog.d_prefix, dialog.d_public, dialog.d_address,
                                           dialog.d_retention, dialog.d_session_row, dialog.d_test,
                                           dialog.d_cors, dialog.d_history))
    dialog.refresh_review()
    text = dialog.review.toPlainText()
    assert "Cost:" not in text and "no approval is needed" in text and dialog.approve.isHidden()
    dialog.close()


def test_web_zoom_scales_become_the_projects_scale_list(plugin, monkeypatch, tmp_path):
    """The button sets the project's scales to the web zooms' (for its CRS:
    an EOV project gets other numbers than Web Mercator), asking before it
    replaces a list of the project's own; each is read back as its zoom."""
    from qgis.core import QgsCoordinateReferenceSystem  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.core.fidelity import zoom as zm  # pylint: disable=import-error,import-outside-toplevel
    from q2vt_plugin.src.publishing.zoom_load import zoom_scale_factor  # pylint: disable=import-error,import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:23700"))
    dialog.profile.view.extent_mode, dialog.profile.view.extent = "fixed", [2119000, 6019000, 2123000, 6023000]
    settings = project.viewSettings()
    settings.setMapScales([1000.0, 5000.0])
    settings.setUseProjectScales(True)
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.No)
    assert not dialog.use_web_zoom_scales()
    assert asked and sorted(settings.mapScales()) == [1000.0, 5000.0]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    assert dialog.use_web_zoom_scales() and settings.useProjectScales()
    scales = sorted(settings.mapScales(), reverse=True)
    assert len(scales) == 23
    factor = zoom_scale_factor(project, QgsRectangle(*dialog.profile.view.extent))
    assert abs(scales[0] - factor) <= 0.5 and scales[0] < zm.WEB_MERCATOR_TOP_SCALE  # EOV at ~47.5°
    zm.configure(factor)
    try:
        assert [zm.interval_from_scales(s, 0).min_zoom for s in scales] == list(range(23))
    finally:
        zm.configure(zm.WEB_MERCATOR_TOP_SCALE)
    dialog.close()


def test_the_simple_view_shows_and_edits_the_same_settings(plugin, monkeypatch, tmp_path):
    """The simple view writes into the advanced view's controls: switching
    either way changes nothing; its layers, information, area, zoom,
    background and folder are the window's settings."""
    from q2vt_plugin.src.gui.detail_scale import SCALES, zoom_for_scale  # pylint: disable=import-error,import-outside-toplevel
    from qgis.PyQt.QtCore import Qt as QtCore_Qt  # pylint: disable=import-outside-toplevel
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    before = dialog._profile_json()  # pylint: disable=protected-access
    dialog.set_simple_view(True, remember=False)
    dialog.set_simple_view(False, remember=False)
    dialog.set_simple_view(True, remember=False)
    assert dialog._profile_json() == before  # pylint: disable=protected-access
    page = dialog.simple
    assert page.title.text() == dialog.e_title.text()
    page.title.setText("Egyszerű térkép")
    page._title_edited("Egyszerű térkép")  # pylint: disable=protected-access
    assert dialog.e_title.text() == "Egyszerű térkép"
    row = next(r for r in range(page.layers.rowCount())
               if page.layers.item(r, 0).data(QtCore_Qt.ItemDataRole.UserRole) == parcels.id())
    page.layers.item(row, 1).setCheckState(QtCore_Qt.CheckState.Unchecked)
    assert parcels.id() not in [c.layer_id for c in dialog.collect().layers if c.included]
    page.layers.item(row, 2).setCheckState(QtCore_Qt.CheckState.Checked)   # information: on the map too
    profile = dialog.collect()
    config = next(c for c in profile.layers if c.layer_id == parcels.id())
    assert config.included and config.popup_fields
    assert not any(p.field.lower() in ("fid", "id") for p in config.popup_fields)
    page.layers.item(row, 2).setCheckState(QtCore_Qt.CheckState.Unchecked)
    assert not next(c for c in dialog.collect().layers if c.layer_id == parcels.id()).popup_fields
    page.auto.setChecked(False)                      # the slider: a map scale
    page.zoom.setValue(len(SCALES) - 1)
    assert dialog.e_max_zoom.value() == zoom_for_scale(page._factor(), SCALES[-1])  # pylint: disable=protected-access
    page.area.setCurrentIndex(page.area.findData("layer"))
    page.area_layer.setCurrentIndex(page.area_layer.findData(parcels.id()))
    profile = dialog.collect()
    assert profile.view.extent_mode == "layer" and profile.view.extent_layer == parcels.id()
    assert profile.view.min_zoom <= profile.view.max_zoom
    page.bg_osm.setChecked(True)
    assert dialog.collect().basemap.kind == "protomaps"
    page.bg_none.setChecked(True)
    assert dialog.collect().basemap.kind == "none"
    page.folder.setText(str(tmp_path / "maps"))
    page._folder_edited(str(tmp_path / "maps"))  # pylint: disable=protected-access
    assert dialog.collect().output.local_directory == str(tmp_path / "maps")
    assert not dialog.btn_publish.isVisible() and page.isVisibleTo(dialog)
    dialog.close()


def test_the_simple_view_exports_locally_whatever_the_destination(plugin, monkeypatch, tmp_path):
    """Make web map: a local export (no upload), no "Published area?" question."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.d_kind.setCurrentIndex(dialog.d_kind.findData("r2"))
    dialog.set_simple_view(True, remember=False)
    assert dialog._confirm_extent()  # pylint: disable=protected-access
    calls = []
    monkeypatch.setattr(dialog, "export_locally", lambda: calls.append("local") or True)
    monkeypatch.setattr(dialog, "publish", lambda: calls.append("publish"))
    dialog.simple.make_map()
    assert calls == ["local"]
    assert "online destination" in dialog.simple.advanced_note.toolTip()
    dialog.close()


def test_the_first_view_question_only_for_new_users(plugin, monkeypatch, tmp_path):
    from qgis.core import QgsSettings  # pylint: disable=import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    settings = QgsSettings()
    asked = []
    monkeypatch.setattr(QMessageBox, "open", lambda box: (asked.append(box.text()), box.done(0)))
    monkeypatch.setattr(QMessageBox, "clickedButton",
                        lambda box: next(b for b in box.buttons() if b.text() == "Simple"))
    try:
        settings.remove(dialog.VIEW_KEY)
        settings.setValue(dialog.GEOMETRY_KEY, dialog.saveGeometry())   # used the window before
        dialog.ask_first_view()
        assert not asked and settings.value(dialog.VIEW_KEY) == "advanced" and not dialog.is_simple_view()
        settings.remove(dialog.VIEW_KEY)
        settings.remove(dialog.GEOMETRY_KEY)                            # a new user
        dialog.ask_first_view()
        assert asked and settings.value(dialog.VIEW_KEY) == "simple" and dialog.is_simple_view()
        dialog.ask_first_view()
        assert len(asked) == 1                                          # once
    finally:
        settings.remove(dialog.VIEW_KEY)
    dialog.close()


def test_the_simple_view_recommends_a_scale_from_the_layers(plugin, monkeypatch, tmp_path):
    """Automatic detail: the features' size sets the scale (small parcels: a
    detailed scale), a layer shown only when zoomed in needs its scale; the
    choice is kept with the project; a preview of the map at that scale."""
    from q2vt_plugin.src.gui.detail_scale import recommend, scale_of_zoom  # pylint: disable=import-error,import-outside-toplevel
    from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    page = dialog.simple
    dialog.profile.view.extent = [2119000, 6019000, 2123000, 6023000]
    dialog.profile.view.extent_mode = "fixed"
    factor = page._factor()  # pylint: disable=protected-access
    box = QgsRectangle(*dialog.profile.view.extent)
    scale, reasons = recommend(dialog.project, [parcels], box, factor, 0)
    assert scale == 50000 and reasons and "676 m across" in reasons[0]   # 1 km Mercator squares at 47.4°N
    parcels.setScaleBasedVisibility(True)
    parcels.setMinimumScale(1000.0)                   # shown from 1:1 000 on: needs 1:500
    assert recommend(dialog.project, [parcels], box, factor, 0)[0] <= 500
    parcels.setScaleBasedVisibility(False)
    dialog.show()
    dialog.set_simple_view(True, remember=False)
    assert page.auto.isChecked()                      # new settings: automatic
    page.auto.setChecked(False)
    assert not dialog.project.readBoolEntry("QWebMap", "simple/autoDetail", True)[0]
    page.auto.setChecked(True)
    assert page.busy.isVisible()                      # measured in the background
    page.wait_for_preview()
    assert not page.busy.isVisible()
    assert abs(scale_of_zoom(factor, dialog.e_max_zoom.value())) <= scale * 1.01
    assert dialog.project.readBoolEntry("QWebMap", "simple/autoDetail", False)[0]
    page.wait_for_preview()
    assert page.preview.pixmap() is not None and not page.preview.pixmap().isNull()
    dialog.close()


def test_the_review_lists_the_feature_labels_and_their_fields(plugin, monkeypatch, tmp_path):
    """Each feature's display-expression label is published in the feature
    lookup (deep links, on by default): the review says so, with its fields."""
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    config = dialog.profile.layer(parcels.id())
    config.included, config.popup_fields, config.deep_links = True, [], True
    expression = "\"note\" || ' ' || \"hrsz\""
    if dialog.current_layer_id == parcels.id():
        dialog.i_display.setText(expression)
        dialog.i_links.setChecked(True)
    else:
        config.display_expression = expression
    dialog.refresh_review()
    text = dialog.review.toPlainText()
    assert f"display expression {expression}), public; fields used: hrsz, note" in text
    dialog.close()


def test_a_relative_or_home_output_folder_is_the_same_for_the_export_and_the_window(plugin, monkeypatch, tmp_path):
    """"web_maps" is in the project's folder (not QGIS's working folder), "~"
    is the home folder: where the export writes and Preview looks."""
    import os  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.publishing.controller import output_folder, publication_dirs  # pylint: disable=import-error
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    assert output_folder("~/x") == os.path.join(os.path.expanduser("~"), "x")
    assert output_folder("web_maps") == os.path.join(str(tmp_path), "web_maps")
    dialog.o_dir.setText("web_maps")
    profile = dialog.collect()
    folder, _ = publication_dirs(profile)
    assert folder == os.path.join(str(tmp_path), "web_maps", profile.slug)
    os.makedirs(folder)
    open(os.path.join(folder, "index.html"), "w", encoding="utf-8").close()
    assert dialog._existing_map_dir() == folder  # pylint: disable=protected-access


def test_showing_the_simple_view_never_replaces_zooms_set_elsewhere(plugin, monkeypatch, tmp_path):
    """Automatic detail is on for new settings, but zooms set in the advanced
    view stay when the simple view is shown (it shows "Choose automatically"
    unticked then); saved settings reopened in the simple view are not
    changed by showing them; the views cannot be switched while exporting."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.profile.view.extent = [2119000, 6019000, 2123000, 6023000]
    dialog.profile.view.extent_mode = "fixed"
    dialog.e_min_zoom.setValue(5)
    dialog.e_max_zoom.setValue(19)
    before = dialog._profile_json()  # pylint: disable=protected-access
    dialog.set_simple_view(True, remember=False)
    dialog.set_simple_view(False, remember=False)
    assert (dialog.e_min_zoom.value(), dialog.e_max_zoom.value()) == (5, 19)
    assert dialog._profile_json() == before  # pylint: disable=protected-access
    assert not dialog.simple.auto.isChecked() and dialog.simple.zoom.isEnabled()
    dialog._busy(True)  # pylint: disable=protected-access
    assert not dialog.btn_simple.isEnabled() and not dialog.btn_advanced.isEnabled()
    dialog._busy(False)  # pylint: disable=protected-access
    assert dialog.btn_simple.isEnabled()
    dialog.simple.auto.setChecked(True)               # ticked again: the automatic choice
    dialog.simple.wait_for_preview()
    assert (dialog.e_min_zoom.value(), dialog.e_max_zoom.value()) != (5, 19)
    dialog.e_min_zoom.setValue(5)
    dialog.e_max_zoom.setValue(19)
    assert dialog.save_settings()
    dialog.close()
    from qgis.core import QgsSettings  # pylint: disable=import-outside-toplevel
    from q2vt_plugin.src.gui.publish_dialog import PublishDialog  # pylint: disable=import-error,import-outside-toplevel
    QgsSettings().setValue(PublishDialog.VIEW_KEY, "simple")
    try:
        again = PublishDialog(iface=None)                # saved, automatic detail on, opened simple
    finally:
        QgsSettings().remove(PublishDialog.VIEW_KEY)
    assert again.is_simple_view()
    assert (again.e_min_zoom.value(), again.e_max_zoom.value()) == (5, 19)
    assert again._profile_json() == again._saved_json  # pylint: disable=protected-access
    again.close()


def test_imported_settings_keep_their_zooms_in_the_simple_view(plugin, monkeypatch, tmp_path):
    """New settings (automatic detail pending), then a settings file imported:
    its zooms are kept when the simple view is shown, "Choose automatically"
    unticked, even when they equal the window's first zooms."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    assert dialog.new_settings
    zooms = (dialog.e_min_zoom.value(), dialog.e_max_zoom.value())
    path = tmp_path / "s.q2vt.json"
    assert dialog.export_settings_file(str(path))
    assert dialog.import_settings_file(str(path), same_map=True)
    calls = []
    monkeypatch.setattr(dialog.simple, "apply_auto", lambda: calls.append(1))
    dialog.set_simple_view(True, remember=False)
    assert not calls and not dialog.simple.auto.isChecked()
    assert (dialog.e_min_zoom.value(), dialog.e_max_zoom.value()) == zooms
    dialog.close()


def test_a_zip_that_cannot_be_made_is_said(plugin, monkeypatch, tmp_path):
    """Make a ZIP to send: a disk or file error is said, no half-written ZIP."""
    import shutil  # pylint: disable=import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    folder = tmp_path / "web_maps" / "terv"
    folder.mkdir(parents=True)
    monkeypatch.setattr(dialog, "_local_map_dir", lambda: str(folder))
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warned.append(a[2]))

    def full(base, *args, **kwargs):
        open(base + ".zip", "wb").close()
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(shutil, "make_archive", full)
    assert dialog.simple.make_zip() == ""
    assert warned and "No space left" in warned[0] and "No space left" in dialog.status.text()
    assert not (tmp_path / "web_maps" / "terv.zip").exists()
    dialog.close()


def test_a_zip_of_a_file_dated_before_1980_is_said(plugin, monkeypatch, tmp_path):
    """A file with an old or zero date (copies from some shares): ZIP cannot
    store it; said, no half-written ZIP."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    folder = tmp_path / "web_maps" / "terv"
    folder.mkdir(parents=True)
    old = folder / "index.html"
    old.write_text("<html></html>", encoding="utf-8")
    os.utime(old, (0, 0))
    monkeypatch.setattr(dialog, "_local_map_dir", lambda: str(folder))
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warned.append(a[2]))
    assert dialog.simple.make_zip() == ""
    assert warned and "1980" in warned[0]
    assert not (tmp_path / "web_maps" / "terv.zip").exists()
    dialog.close()


def test_the_simple_view_fits_a_laptop_screen_without_scrolling(plugin, monkeypatch, tmp_path):
    """Everything in one screen at 1000 x 640 (a 1366 x 768 laptop): no scroll
    area, the Make web map button and Close in sight; the window is not held
    wide by the hidden advanced view; Cancel only while a map is made; the
    preview is drawn at its own size and follows the window's."""
    from qgis.PyQt.QtWidgets import QScrollArea  # pylint: disable=import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.profile.view.extent = [2119000, 6019000, 2123000, 6023000]
    dialog.profile.view.extent_mode = "fixed"
    dialog.set_simple_view(True, remember=False)
    page = dialog.simple
    assert page.findChild(QScrollArea) is None
    assert dialog.minimumSizeHint().width() <= 1000 and dialog.minimumSizeHint().height() <= 600
    dialog.resize(1000, 640)
    dialog.show()
    _settle()
    page.wait_for_preview()
    for widget in (page.make, page.close_button, page.folder, page.bg_osm, page.preview):
        corner = widget.mapTo(dialog, widget.rect().bottomRight())
        assert widget.isVisible() and corner.y() <= dialog.height() and corner.x() <= dialog.width(), widget
    assert not dialog.btn_close.isVisible() and not dialog.btn_cancel.isVisible()
    assert not page.cancel.isVisible()
    dialog._busy(True)  # pylint: disable=protected-access
    assert page.cancel.isVisible() and page.cancel.isEnabled() and not page.make.isEnabled()
    assert not page.settings_area.isEnabled() and not page.close_button.isEnabled()
    dialog._busy(False)  # pylint: disable=protected-access
    assert not page.cancel.isVisible() and page.make.isEnabled()
    _settle()
    page.wait_for_preview()
    first = page._drawn_size  # pylint: disable=protected-access
    assert first == page.preview.contentsRect().size()
    dialog.resize(1300, 820)
    _settle()
    page.wait_for_preview()
    assert page._drawn_size == page.preview.contentsRect().size()  # pylint: disable=protected-access
    assert page._drawn_size.width() > first.width() and page._drawn_size.height() > first.height()  # pylint: disable=protected-access
    dialog.set_simple_view(False, remember=False)
    assert dialog.btn_close.isVisible()
    dialog.close()


def test_the_preview_can_be_dragged_to_look_around(plugin, monkeypatch, tmp_path):
    """Dragging the preview draws it moved by the drag, kept inside the area;
    the place stays when the window is resized; a double-click goes back to
    where the area has most detail."""
    from qgis.PyQt.QtCore import QPoint  # pylint: disable=import-outside-toplevel
    from qgis.PyQt.QtTest import QTest  # pylint: disable=import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.profile.view.extent = [2119000, 6019000, 2123000, 6023000]
    dialog.profile.view.extent_mode = "fixed"
    dialog.set_simple_view(True, remember=False)
    page = dialog.simple
    dialog.resize(1000, 640)
    dialog.show()
    _settle()
    page.wait_for_preview()
    assert not page.preview.pixmap().isNull()
    before = page._drawn_settings  # pylint: disable=protected-access
    centre, step = before.extent().center(), before.mapUnitsPerPixel()
    left = Qt.MouseButton.LeftButton
    start = page.preview.rect().center()
    QTest.mousePress(page.preview, left, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(page.preview, start + QPoint(30, 20))
    QTest.mouseRelease(page.preview, left, Qt.KeyboardModifier.NoModifier, start + QPoint(40, 20))
    page.wait_for_preview()
    after = page._drawn_settings.extent().center()  # pylint: disable=protected-access
    assert abs(after.x() - (centre.x() - 40 * step)) < step and abs(after.y() - (centre.y() + 20 * step)) < step
    assert "dragged" in page.preview.toolTip()
    dialog.resize(1300, 820)  # (redrawn at the new size, at the same place)
    _settle()
    page.wait_for_preview()
    moved = page._drawn_settings.extent().center()  # pylint: disable=protected-access
    assert abs(moved.x() - after.x()) < step and abs(moved.y() - after.y()) < step
    QTest.mousePress(page.preview, left, Qt.KeyboardModifier.NoModifier, start)  # (far out: kept in the area)
    QTest.mouseRelease(page.preview, left, Qt.KeyboardModifier.NoModifier, start + QPoint(-5000, 5000))
    page.wait_for_preview()
    _xmin, _ymin, xmax, ymax = dialog.profile.view.extent
    assert page._pan.x() == xmax and page._pan.y() == ymax  # pylint: disable=protected-access
    QTest.mouseDClick(page.preview, left, Qt.KeyboardModifier.NoModifier, start)
    page.wait_for_preview()
    assert page._pan is None and "most detail" in page.preview.toolTip()  # pylint: disable=protected-access
    # A slow drawing: what it has drawn so far over the moved picture.
    from qgis.PyQt.QtGui import QColor, QImage, QPixmap  # pylint: disable=import-outside-toplevel

    class Slow:
        @staticmethod
        def isActive():  # noqa: N802
            return True

        @staticmethod
        def renderedImage():  # noqa: N802
            image = QImage(40, 20, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor(0, 0, 0, 0))
            image.setPixelColor(0, 0, QColor(0, 0, 255))
            return image
    moved = QPixmap(40, 20)
    moved.fill(QColor(255, 0, 0))
    page._preview_job, page._progress_base = Slow(), moved  # pylint: disable=protected-access
    page._show_progress()  # pylint: disable=protected-access
    shown = page.preview.pixmap().toImage()
    assert shown.pixelColor(0, 0) == QColor(0, 0, 255) and shown.pixelColor(5, 5) == QColor(255, 0, 0)
    page._preview_job = None  # pylint: disable=protected-access
    dialog.close()


def test_the_first_preview_is_drawn_once_at_its_final_size(plugin, monkeypatch, tmp_path):
    """The reasons of the automatic detail take lines from the preview: it was
    drawn at its first size, then again at the smaller one (a heavy project,
    e.g. a slow web layer, waited for both)."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    assert dialog.new_settings
    dialog.profile.view.extent = [2119000, 6019000, 2123000, 6023000]
    dialog.profile.view.extent_mode = "fixed"
    page = dialog.simple
    sizes = []
    draw = page._draw  # pylint: disable=protected-access

    def counted(centre):
        sizes.append(page._preview_size())  # pylint: disable=protected-access
        return draw(centre)
    monkeypatch.setattr(page, "_draw", counted)
    dialog.set_simple_view(True, remember=False)
    dialog.resize(1000, 640)
    dialog.show()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and (not sizes or page._measure_task is not None  # pylint: disable=protected-access
                                           or page._preview_job is not None  # pylint: disable=protected-access
                                           or page._preview_timer.isActive()):  # pylint: disable=protected-access
        QCoreApplication.processEvents()
        time.sleep(0.01)
    _settle()
    assert page.auto.isChecked() and page._reasons  # pylint: disable=protected-access
    assert sizes == [page.preview.contentsRect().size()], sizes
    dialog.close()


def test_slow_layers_are_measured_from_what_was_read_in_time(plugin):  # pylint: disable=unused-argument
    """A slow database or web service: the measuring stops reading after its
    time and uses the features read by then (said in the reasons)."""
    from qgis.core import (Qgis, QgsCoordinateReferenceSystem, QgsFeature,  # pylint: disable=import-outside-toplevel
                           QgsGeometry, QgsPointXY, QgsRectangle)
    from q2vt_plugin.src.gui import detail_scale  # pylint: disable=import-error,import-outside-toplevel

    class Slow:
        @staticmethod
        def getFeatures(_request):  # noqa: N802
            n = 0
            while True:
                time.sleep(0.002)
                feature = QgsFeature()
                point = QgsPointXY(2119000 + n % 400 * 10, 6019000 + n // 400 * 10)
                feature.setGeometry(QgsGeometry.fromPointXY(point))
                n += 1
                yield feature
    crs = QgsCoordinateReferenceSystem("EPSG:3857")
    layers = [detail_scale.LayerInput("slow", crs, Qgis.GeometryType.Point, Slow(), 0.0)]
    box = QgsRectangle(2119000, 6019000, 2123000, 6023000)
    started = time.monotonic()
    sample = detail_scale.sample_inputs(layers, box, QgsProject.instance().transformContext(), seconds=0.5)
    assert time.monotonic() - started < 1.5
    assert sample.partial and 0 < len(sample.layers[0].features) < detail_scale.POINT_SAMPLE
    _scale, reasons = detail_scale.recommend_from(sample, box, 559082264.0, 0)
    assert any("slow to read" in reason for reason in reasons)


def test_the_layers_are_read_once_for_the_zoom_and_the_size(plugin, monkeypatch, tmp_path):
    """Moving the zoom slider or resizing the window draws the preview again
    without reading the layers again; another area reads them again."""
    from q2vt_plugin.src.gui import simple_page  # pylint: disable=import-error,import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.profile.view.extent = [2119000, 6019000, 2123000, 6023000]
    dialog.profile.view.extent_mode = "fixed"
    page = dialog.simple
    tasks = []
    task_class = simple_page.MeasureTask

    def counted(*args, **kwargs):
        tasks.append(1)
        return task_class(*args, **kwargs)
    monkeypatch.setattr(simple_page, "MeasureTask", counted)
    dialog.set_simple_view(True, remember=False)
    dialog.resize(1000, 640)
    dialog.show()
    _settle()
    page.wait_for_preview()
    read = len(tasks)
    assert read >= 1 and page._sample is not None  # pylint: disable=protected-access
    page.zoom.setValue(page.zoom.value() - 1)
    _settle()
    page.wait_for_preview()
    dialog.resize(1300, 820)
    _settle()
    page.wait_for_preview()
    assert len(tasks) == read
    assert page._drawn_size == page.preview.contentsRect().size()  # pylint: disable=protected-access
    dialog.profile.view.extent = [2119500, 6019500, 2122500, 6022500]
    page._render_preview()  # pylint: disable=protected-access
    page.wait_for_preview()
    assert len(tasks) == read + 1
    dialog.close()


def test_an_empty_map_cannot_be_made(plugin, monkeypatch, tmp_path):
    """No layer to publish and no background map: Export locally, Publish and
    Make web map are off (with the reason); a layer or a background map
    alone turns them on."""
    from q2vt_plugin.src.gui.publish_dialog import COL_PUBLISH  # pylint: disable=import-error,import-outside-toplevel
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.show()
    page = dialog.simple
    buttons = (dialog.btn_export, dialog.btn_publish, page.make)
    assert all(button.isEnabled() for button in buttons)
    item = next(dialog._tree_items())  # pylint: disable=protected-access
    item.setCheckState(COL_PUBLISH, Qt.CheckState.Unchecked)
    dialog.b_kind.setCurrentIndex(dialog.b_kind.findData("none"))
    assert dialog.map_is_empty()
    assert not any(button.isEnabled() for button in buttons)
    assert "empty" in dialog.btn_export.toolTip()
    dialog._busy(True)  # pylint: disable=protected-access
    dialog._busy(False)  # pylint: disable=protected-access
    assert not any(button.isEnabled() for button in buttons)  # (still empty after an export)
    dialog.b_kind.setCurrentIndex(dialog.b_kind.findData("protomaps"))
    assert all(button.isEnabled() for button in buttons) and "empty" not in dialog.btn_export.toolTip()
    dialog.b_kind.setCurrentIndex(dialog.b_kind.findData("none"))
    page.bg_osm.setChecked(True)  # (the simple view's background)
    assert page.make.isEnabled()
    page.bg_none.setChecked(True)
    assert not page.make.isEnabled()
    item.setCheckState(COL_PUBLISH, Qt.CheckState.Checked)
    assert all(button.isEnabled() for button in buttons)
    dialog.close()


def test_the_field_table_has_room_for_its_fields(plugin, monkeypatch, tmp_path):
    """The Interaction tab's field table was squeezed to its header and a row
    or two: room for about 12 fields, the tab scrolls instead."""
    dialog, _ = _dialog(plugin, monkeypatch, tmp_path)
    dialog.set_simple_view(False, remember=False)
    dialog.resize(1300, 700)
    dialog.show()
    dialog.tabs.setCurrentIndex(1)
    _settle(0.2)
    row = dialog.i_fields.verticalHeader().defaultSectionSize()
    assert dialog.i_fields.height() >= dialog.i_fields.horizontalHeader().height() + 12 * row
    dialog.close()


def _open(**_):
    from q2vt_plugin.src.gui.publish_dialog import PublishDialog  # pylint: disable=import-error
    return PublishDialog(iface=None)


def test_settings_of_a_layer_whose_source_is_missing_stay(plugin, monkeypatch, tmp_path):
    """A moved file or an offline database: the layer has no fields to show,
    its saved popups, keys, parcel report and house number fields stay."""
    from q2vt_plugin.src.publishing.models import FilterField, PopupField  # pylint: disable=import-error
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    profile, layer_id = dialog.collect(), parcels.id()
    config = profile.layer(layer_id)
    config.popup_fields, config.search_fields = [PopupField("hrsz", "Lot", "string")], ["hrsz"]
    config.key_fields, config.filter_fields = ["hrsz"], [FilterField("zone", "values", "")]
    info = profile.parcel_info
    info.parcel_layer_id, info.key_field, info.fields = layer_id, "hrsz", [PopupField("terulet", "Area", "number")]
    info.zoning_layer_id, info.zoning_code_field = layer_id, "zone"
    info.zoning_fields = [PopupField("zone", "Zone", "string")]
    profile.interaction.address_layer_id, profile.interaction.address_number_field = layer_id, "hrsz"
    dialog._populate(copy.deepcopy(profile))  # pylint: disable=protected-access
    assert dialog.save_settings() and dialog.profile.parcel_info.key_field == "hrsz"
    dialog.close()
    project = QgsProject.instance()
    assert project.write()
    file_name = project.fileName()
    del parcels, config, info, profile
    project.clear()
    os.rename(tmp_path / "parcels.gpkg", tmp_path / "moved.gpkg")
    assert project.read(file_name) and not project.mapLayer(layer_id).isValid()
    dialog = _open()
    dialog.show()
    for index in range(dialog.tabs.count()):
        dialog.tabs.setCurrentIndex(index)
    profile = dialog.collect()
    config, info = profile.layer(layer_id), profile.parcel_info
    assert [f.field for f in config.popup_fields] == config.search_fields == config.key_fields == ["hrsz"]
    assert [f.field for f in config.filter_fields] == ["zone"]
    assert (info.key_field, [f.field for f in info.fields]) == ("hrsz", ["terulet"])
    assert (info.zoning_code_field, [f.field for f in info.zoning_fields]) == ("zone", ["zone"])
    assert (profile.interaction.address_layer_id, profile.interaction.address_number_field) == (layer_id, "hrsz")
    dialog.close()


def test_a_name_order_or_view_changed_since_the_export_is_exported_again(plugin, monkeypatch, tmp_path):
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    root = QgsProject.instance().layerTreeRoot()
    group = root.addGroup("Plan")
    dialog._watch_export()  # pylint: disable=protected-access
    from qgis.core import QgsMapThemeCollection
    for change in (lambda: parcels.setName("Telkek"), lambda: group.setName("Terv"),
                   lambda: root.insertChildNode(0, group.clone()),
                   lambda: QgsProject.instance().mapThemeCollection().insert(
                       "Nézet", QgsMapThemeCollection.MapThemeRecord())):
        dialog.local_profile_json = "exported"
        change()
        assert dialog.local_profile_json is None
    dialog.close()


def test_two_groups_of_the_same_name_can_be_saved(plugin, monkeypatch, tmp_path):
    from q2vt_plugin.src.gui.publish_dialog import COL_VISIBLE, UNCHECKED  # pylint: disable=import-error
    dialog, _parcels = _dialog(plugin, monkeypatch, tmp_path)
    dialog.close()
    root = QgsProject.instance().layerTreeRoot()
    root.addGroup("Plan")
    root.addGroup("Plan")
    dialog = _open()
    for item in dialog._group_items():  # pylint: disable=protected-access
        item.setCheckState(COL_VISIBLE, UNCHECKED)
    assert dialog.save_settings() and len(dialog.profile.groups) == 1
    dialog.close()


def test_saving_the_project_saves_the_open_windows_settings(plugin, monkeypatch, tmp_path):
    from q2vt_plugin.src.gui import publication_profiles as store  # pylint: disable=import-error
    dialog, _parcels = _dialog(plugin, monkeypatch, tmp_path)
    dialog.show()
    dialog.e_title.setText("Új cím")
    project = QgsProject.instance()
    assert project.write() and not project.isDirty()
    dialog.hide()
    file_name = project.fileName()
    project.clear()
    assert project.read(file_name)
    assert store.active_profile(project)[0].title == "Új cím"


def test_the_list_follows_group_names_views_and_report_layers(plugin, monkeypatch, tmp_path):
    from qgis.core import QgsMapThemeCollection, QgsVectorLayer
    from q2vt_plugin.src.gui.publish_dialog import CHECKED, COL_VISIBLE, UNCHECKED  # pylint: disable=import-error
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    dialog.close()
    project = QgsProject.instance()
    themes = project.mapThemeCollection()
    outer = project.layerTreeRoot().addGroup("Plan")
    outer.addGroup("Zones")
    for name in ("Old", "Kept"):
        themes.insert(name, QgsMapThemeCollection.MapThemeRecord())
    other = QgsVectorLayer("Polygon?crs=EPSG:3857&field=a:int", "Another", "memory")
    project.addMapLayer(other)
    dialog = _open()
    for item in dialog._group_items():  # pylint: disable=protected-access
        item.setCheckState(COL_VISIBLE, UNCHECKED)
    for row in range(dialog.themes_list.count()):
        dialog.themes_list.item(row).setCheckState(CHECKED)
    dialog.p_enabled.setChecked(True)
    dialog.p_layer.setLayer(parcels)
    dialog.p_zoning.setLayer(parcels)
    outer.setName("Plan 2026")
    themes.renameMapTheme("Kept", "Renamed")
    themes.removeMapTheme("Old")
    themes.insert("New", QgsMapThemeCollection.MapThemeRecord())
    project.addMapLayer(QgsVectorLayer("LineString?crs=EPSG:3857", "Cut", "memory"))
    project.removeMapLayer(parcels.id())
    _settle()
    profile = dialog.collect()
    assert sorted(group.path for group in profile.groups) == [["Plan 2026"], ["Plan 2026", "Zones"]]
    assert not any(group.initially_visible for group in profile.groups)
    shown = [dialog.themes_list.item(row).text() for row in range(dialog.themes_list.count())]
    assert sorted(shown) == ["New", "Renamed"] and profile.themes.names == ["Renamed"]
    assert profile.parcel_info.parcel_layer_id == "" and profile.parcel_info.zoning_layer_id == ""
    assert [dialog.p_cuts.item(row).text() for row in range(dialog.p_cuts.count())] == ["Cut"]
    assert dialog.p_restrictions.rowCount() == 2
    dialog.p_enabled.setChecked(False)
    dialog.close()


def test_the_map_view_is_cut_to_what_a_web_map_shows(plugin, monkeypatch, tmp_path):
    from types import SimpleNamespace

    from qgis.core import QgsCoordinateReferenceSystem
    dialog, _parcels = _dialog(plugin, monkeypatch, tmp_path)
    canvas = SimpleNamespace(extent=lambda: QgsRectangle(10, 40, 40, 89.9), mapSettings=lambda: SimpleNamespace(
        destinationCrs=lambda: QgsCoordinateReferenceSystem("EPSG:4326")))
    dialog.iface = SimpleNamespace(mapCanvas=lambda: canvas)
    extent = dialog._canvas_extent_3857()  # pylint: disable=protected-access
    assert extent[3] <= 20037508.35 and extent[1] < extent[3]
    dialog.iface = None
    dialog.close()


def test_simple_page_scales(plugin, monkeypatch, tmp_path):
    """The preview is drawn at the scale asked for (degrees too), the slider
    keeps the scale chosen when the page is shown again, and a removed last
    layer greys the make buttons."""
    from qgis.core import QgsCoordinateReferenceSystem
    from qgis.PyQt.QtCore import QSize
    from q2vt_plugin.src.gui.detail_scale import SCALES, preview_settings  # pylint: disable=import-error
    dialog, parcels = _dialog(plugin, monkeypatch, tmp_path)
    project = QgsProject.instance()
    extent = QgsRectangle(2119000, 6019000, 2123000, 6023000)
    for epsg in (4326, 3857, 23700):
        project.setCrs(QgsCoordinateReferenceSystem(f"EPSG:{epsg}"))
        settings = preview_settings(project, [parcels], extent, 25000, QSize(600, 400), extent.center())
        assert abs(settings.scale() - 25000) < 50, epsg
    dialog.set_simple_view(True, remember=False)
    page = dialog.simple
    page.auto.setChecked(False)
    for index in range(len(SCALES)):
        page.zoom.setValue(index)
        page.refresh()
        assert page.zoom.value() == index
    assert page.make.isEnabled()
    project.removeMapLayer(parcels.id())
    _settle()
    assert dialog.map_is_empty() and not page.make.isEnabled()
    page.wait_for_preview()
    dialog.close()
