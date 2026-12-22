"""
simple_page.py

The Publish window's simple view: the few settings a first web map needs,
in plain words, and one button that makes it in the local output folder.

It has no settings of its own. Every control reads and writes the
advanced view's controls (and the window's layer settings), so the two
views always show the same settings, switching never changes or loses
anything, and the window saves and exports them as it always does.
"""

import math
import os
import shutil

from qgis.core import QgsMapLayer, QgsRasterLayer
from qgis.PyQt.QtCore import QCoreApplication, QSize, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QPainter, QPixmap
from qgis.PyQt.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame,
                                 QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressBar,
                                 QPushButton, QRadioButton, QSizePolicy, QSlider, QTableWidget, QToolButton,
                                 QTableWidgetItem, QVBoxLayout, QWidget)

PREVIEW_MIN = QSize(300, 150)  # the preview grows with the window from this
# Per project: the detail chosen automatically (simple view), or the slider's.
AUTO_SCOPE, AUTO_KEY = "QWebMap", "simple/autoDetail"
# Fields left out of "Show its information when clicked": ids and the
# like, not information for visitors.
TECHNICAL_FIELDS = {"fid", "id", "ogc_fid", "objectid", "gid", "oid", "rowid", "pk", "uuid", "guid",
                    "shape_length", "shape_area", "shape_leng"}
CHECKED, UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked

from .detail_scale import (SCALES, MeasureTask, measure_sample, nearest_index, nice, preview_settings,  # noqa: E402
                           scale_of_zoom, snapshot, zoom_for_scale)


def tr(text: str) -> str:
    return QCoreApplication.translate("PublishDialog", text)


def visitor_fields(layer):
    """The fields "Show its information when clicked" publishes: all but ids,
    technical and binary ones."""
    out = []
    for field in layer.fields():
        name = field.name()
        low = name.lower()
        if low in TECHNICAL_FIELDS or low.startswith("q2vt") or low.endswith("_id"):
            continue
        if "blob" in field.typeName().lower() or "binary" in field.typeName().lower():
            continue
        out.append(name)
    return out


def _current_release_dir(folder: str) -> str:
    """The current release of a map kept in versions (releases/, current.json;
    newer than a flat export into the same folder), else ""."""
    import json  # pylint: disable=import-outside-toplevel
    from ..publishing.controller import FLAT_STATE  # pylint: disable=import-outside-toplevel
    from ..publishing.errors import PublishingError  # pylint: disable=import-outside-toplevel
    from ..publishing.web_builder import read_current  # pylint: disable=import-outside-toplevel
    try:
        current = read_current(folder)
    except (OSError, ValueError, PublishingError):
        return ""
    if not current:
        return ""
    try:
        with open(os.path.join(folder, FLAT_STATE), encoding="utf-8") as handle:
            flat = json.load(handle).get("release") or ""
    except (OSError, ValueError, AttributeError):
        flat = ""
    release = os.path.join(folder, "releases", current["releaseId"])
    return release if os.path.isdir(release) and str(flat) < current["releaseId"] else ""


def _heading(text: str) -> QLabel:
    return QLabel(f"<b>{text}</b>")


def short_scale(scale: float) -> str:
    """1:100k, 1:10k, 1:1000: the slider's labels (the full scale in their tooltips)."""
    value = int(round(scale))
    return f"1:{value // 1000}k" if value >= 10000 and value % 1000 == 0 else f"1:{value}"


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 0.9)
    font.setItalic(True)
    label.setFont(font)
    return label


class SimplePage(QWidget):
    """The simple view of ``dialog`` (a PublishDialog): every setting and the
    button that makes the map in one screen (two columns, no scrolling on a
    1366 x 768 screen); explanations in tooltips."""

    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self._updating = False
        self.setToolTip(tr("Make a web map of this project in a few steps. It is written to a folder on "
                           "this computer, ready to open in a browser or to copy to any web server. "
                           "The settings are kept in the project."))
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        # The settings (disabled while a map is made; the bar's Cancel is not).
        self.settings_area = QWidget()
        columns = QHBoxLayout(self.settings_area)
        columns.setContentsMargins(10, 6, 10, 6)
        columns.setSpacing(16)
        page_layout.addWidget(self.settings_area, 1)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(4)
        right.setSpacing(4)
        columns.addLayout(left, 11)
        columns.addLayout(right, 10)

        # Title
        row = QHBoxLayout()
        row.addWidget(_heading(tr("Title")))
        self.title = QLineEdit()
        self.title.setPlaceholderText(tr("e.g. Town map of Arló"))
        self.title.setToolTip(tr("The web map's title; its address name is made from it."))
        self.title.textEdited.connect(self._title_edited)
        row.addWidget(self.title, 1)
        left.addLayout(row)

        # Layers
        row = QHBoxLayout()
        row.addWidget(_heading(tr("Layers")))
        row.addStretch(1)
        visible = QPushButton(tr("Use visible in QGIS"))
        visible.setToolTip(tr("Put exactly the layers visible in QGIS on the map."))
        visible.clicked.connect(self._use_visible_layers)
        row.addWidget(visible)
        left.addLayout(row)
        self.layers = QTableWidget(0, 3)
        self.layers.setHorizontalHeaderLabels([tr("Layer"), tr("On map"), tr("Info on click")])
        self.layers.horizontalHeaderItem(1).setToolTip(tr("Publish the layer on the web map."))
        self.layers.horizontalHeaderItem(2).setToolTip(tr(
            "A click on a feature shows its attributes (without ids). Anyone who opens the map can see them."))
        header = self.layers.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.layers.verticalHeader().setVisible(False)
        self.layers.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.layers.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.layers.setMinimumHeight(120)
        self.layers.verticalHeader().setDefaultSectionSize(self.layers.fontMetrics().height() + 8)
        self.layers.itemChanged.connect(self._layer_item_changed)
        left.addWidget(self.layers, 1)
        left.addWidget(_hint(tr("ⓘ Clicked information (attributes, without ids) is visible to anyone "
                                "who opens the map.")))

        # Area
        row = QHBoxLayout()
        row.addWidget(_heading(tr("Area")))
        self.area = QComboBox()
        self.area.addItem(tr("What the QGIS map shows now"), "canvas")
        self.area.addItem(tr("The extent of a layer"), "layer")
        self.area.currentIndexChanged.connect(self._area_changed)
        row.addWidget(self.area, 1)
        right.addLayout(row)
        self.area_layer = QComboBox()
        self.area_layer.currentIndexChanged.connect(self._area_changed)
        right.addWidget(self.area_layer)
        self.area_info = _hint("")
        right.addWidget(self.area_info)

        # How close visitors can zoom: a map scale, chosen from the project
        # by default, with the project's own map drawn at it.
        row = QHBoxLayout()
        zoom_heading = _heading(tr("Zoom in to"))
        zoom_heading.setToolTip(tr("How close visitors can zoom: a QGIS map scale, in the project's CRS."))
        row.addWidget(zoom_heading)
        row.addStretch(1)
        self.auto = QCheckBox(tr("Automatic"))
        self.auto.setToolTip(tr("Choose the scale from the project: the smallest typical features of the "
                                "layers on the map clearly visible."))
        self.auto.toggled.connect(self._auto_toggled)
        row.addWidget(self.auto)
        right.addLayout(row)
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(0, len(SCALES) - 1)
        self.zoom.setPageStep(1)
        self.zoom.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.zoom.setTickInterval(1)
        self.zoom.valueChanged.connect(self._zoom_changed)
        right.addWidget(self.zoom)
        scales_row = QHBoxLayout()  # under the stops: the first and last at the ends
        scales_row.setSpacing(0)
        for index, scale in enumerate(SCALES):
            if index:
                scales_row.addStretch(1)
            label = QLabel(short_scale(scale) if index in (0, 3, 6, len(SCALES) - 1) else "")
            label.setToolTip(nice(scale))
            small = label.font()
            small.setPointSizeF(small.pointSizeF() * 0.8)
            label.setFont(small)
            scales_row.addWidget(label)
        right.addLayout(scales_row)
        self.zoom_info = _hint("")
        right.addWidget(self.zoom_info)
        self.preview = QLabel()
        self.preview.setMinimumSize(PREVIEW_MIN)
        # The space the layout gives it, not its picture's size (a picture
        # drawn larger would grow the label and be drawn larger again).
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.preview.setFrameShape(QFrame.Shape.Box)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setToolTip(tr("What visitors see when fully zoomed in, where the area has most detail"))
        self.preview.setCursor(Qt.CursorShape.OpenHandCursor)
        right.addWidget(self.preview, 1)
        self.preview.installEventFilter(self)
        # Dragging the preview: ``_pan`` the centre chosen (EPSG:3857) for
        # ``_pan_key`` (area and layers; another area or other layers: the
        # automatic centre again); ``_drawn_settings`` the map last drawn.
        self._pan = None
        self._pan_key = None
        self._drawn_settings = None
        self._drag = None  # (press position, the pixmap then)
        # The layers read for the measuring, (key, Sample): read once for this
        # area and these layers while the view is shown (zoom, size: at once).
        self._sample = None
        self._moved = None  # (the picture moved by the last drag: under its new drawing while it runs)
        self._progress_base = None
        # A slow drawing (a heavy project) shows what is drawn so far, on the
        # moved picture, as QGIS's own map does.
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(700)
        self._progress_timer.timeout.connect(self._show_progress)
        # While the layers are measured and the preview drawn (in the
        # background: a large project does not freeze the window).
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setFixedHeight(6)
        policy = self.busy.sizePolicy()
        policy.setRetainSizeWhenHidden(True)  # (the preview keeps its size while it is drawn)
        self.busy.setSizePolicy(policy)
        self.busy.setVisible(False)
        right.addWidget(self.busy)
        self._preview_job = None
        self._measure_task = None
        self._tasks = set()  # (every task until it ends: its Python object must outlive it)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(250)
        self._preview_timer.timeout.connect(self._render_preview)
        self._auto_timer = QTimer(self)  # (measuring the layers takes a moment: after a burst of changes)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.setInterval(400)
        self._auto_timer.timeout.connect(self.apply_auto)
        self._reasons = []
        self._drawn_size = None  # (the preview's size it was last drawn at)
        # (min zoom, max zoom) the automatic detail gave (or new settings'
        # defaults, nobody's choice): "Choose automatically" is ticked only
        # while the window's zooms are these, so zooms set elsewhere (the
        # advanced view, a settings file) are never replaced just by showing
        # this page. ``_auto_pending``: new settings, not chosen yet.
        self._auto_zooms = None
        self._auto_pending = False

        # Background map
        row = QHBoxLayout()
        row.addWidget(_heading(tr("Background")))
        self.bg_none = QRadioButton(tr("None"))
        self.bg_none.setToolTip(tr("Only the project's layers"))
        self.bg_osm = QRadioButton(tr("OpenStreetMap"))
        self.bg_osm.setToolTip(tr("Streets, water and place names under your layers, downloaded for the area "
                                  "while the map is made (an internet connection is needed then, not later)."))
        self.bg_group = QButtonGroup(self)
        for button in (self.bg_none, self.bg_osm):
            self.bg_group.addButton(button)
            row.addWidget(button)
            button.toggled.connect(self._background_changed)
        row.addStretch(1)
        right.addLayout(row)

        # Folder
        row = QHBoxLayout()
        row.addWidget(_heading(tr("Folder")))
        self.folder = QLineEdit()
        self.folder.setToolTip(tr("The web map is saved in a folder of its own in this folder. To put it "
                                  "online, copy that folder to any web server, or use Publish in the "
                                  "advanced view (Cloudflare R2, S3 or an SSH server)."))
        self.folder.textEdited.connect(self._folder_edited)
        browse = QPushButton(tr("…"))
        browse.setToolTip(tr("Browse…"))
        browse.setMaximumWidth(40)
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        right.addLayout(row)

        # Make it, open it, close: one row, always in sight.
        bar = QFrame()
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(10, 4, 10, 4)
        self.make = QPushButton(tr("Make web map"))
        font = self.make.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        font.setBold(True)
        self.make.setFont(font)
        self.make.setMinimumHeight(36)
        self.make.setMinimumWidth(200)
        self.make.setDefault(True)
        self.make.clicked.connect(self.make_map)
        bar_layout.addWidget(self.make)
        self.open_browser = QPushButton(tr("Open in browser"))
        self.open_browser.clicked.connect(self.dialog.preview)
        self.open_folder = QPushButton(tr("Open folder"))
        self.open_folder.clicked.connect(self.dialog.open_folder)
        self.zip = QPushButton(tr("Make a ZIP to send"))
        self.zip.setToolTip(tr("One file with the whole web map, e.g. to send to a colleague or a web host"))
        self.zip.clicked.connect(self.make_zip)
        for button in (self.open_browser, self.open_folder, self.zip):
            button.setMinimumHeight(36)
            bar_layout.addWidget(button)
        bar_layout.addStretch(1)
        # Advanced settings in use: named in the tooltip; a click shows them.
        self.advanced_note = QToolButton()
        self.advanced_note.setText(tr("ⓘ Advanced settings"))
        self.advanced_note.setAutoRaise(True)
        self.advanced_note.clicked.connect(lambda: self.dialog.set_simple_view(False))
        bar_layout.addWidget(self.advanced_note)
        self.cancel = QPushButton(tr("Cancel"))
        self.cancel.clicked.connect(self.dialog.cancel)
        self.cancel.setVisible(False)  # while a map is made (PublishDialog._busy)
        bar_layout.addWidget(self.cancel)
        self.close_button = QPushButton(tr("Close"))
        self.close_button.clicked.connect(self.dialog.close)
        bar_layout.addWidget(self.close_button)
        page_layout.addWidget(bar)

    def showEvent(self, event):  # noqa: N802 - the layers read again (edited meanwhile)
        self._sample = None
        super().showEvent(event)

    def set_busy(self, busy: bool):
        """While a map is made: the settings and the buttons but Cancel off."""
        self.settings_area.setEnabled(not busy)
        for button in (self.make, self.open_browser, self.open_folder, self.zip, self.advanced_note,
                       self.close_button):
            button.setEnabled(not busy)
        self.cancel.setVisible(busy)
        self.cancel.setEnabled(busy)
        if not busy:
            self.update_buttons()
            if self.isVisible() and self._drawn_size is not None and self._preview_size() != self._drawn_size:
                self._preview_timer.start()  # (resized while the map was made: drawing was stopped)

    def eventFilter(self, watched, event):  # noqa: N802 - the preview follows its own size; dragging
        from qgis.PyQt.QtCore import QEvent  # pylint: disable=import-outside-toplevel
        if watched is self.preview:
            kind = event.type()
            if kind == QEvent.Type.Resize and self.isVisible() \
                    and self._drawn_size is not None and self._preview_size() != self._drawn_size:
                self._preview_timer.start()  # (after the resizing stops)
            elif kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease,
                          QEvent.Type.MouseButtonDblClick) and self._mouse(kind, event):
                return True
        return super().eventFilter(watched, event)

    def _mouse(self, kind, event) -> bool:
        """Drag the preview to look around; a double-click goes back to where
        the area has most detail."""
        from qgis.PyQt.QtCore import QEvent  # pylint: disable=import-outside-toplevel
        left = event.button() == Qt.MouseButton.LeftButton
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        if kind == QEvent.Type.MouseButtonDblClick and left:
            self._drag = None
            if self._pan is not None:
                self._pan = None
                self._render_preview()
            return True
        if kind == QEvent.Type.MouseButtonPress and left:
            pixmap = self.preview.pixmap()
            if self._drawn_settings is None or pixmap is None or pixmap.isNull():
                return False
            self._drag = (pos, QPixmap(pixmap))
            self.preview.setCursor(Qt.CursorShape.ClosedHandCursor)
            return True
        if self._drag is None:
            return False
        start, pixmap = self._drag
        dx, dy = pos.x() - start.x(), pos.y() - start.y()
        moved = QPixmap(pixmap.size())
        moved.fill(self.dialog.project.backgroundColor())
        painter = QPainter(moved)
        painter.drawPixmap(dx, dy, pixmap)
        painter.end()
        if kind == QEvent.Type.MouseMove:
            self.preview.setPixmap(moved)
            return True
        if kind == QEvent.Type.MouseButtonRelease and left:
            self._drag = None
            self.preview.setCursor(Qt.CursorShape.OpenHandCursor)
            if abs(dx) + abs(dy) < 3:
                self.preview.setPixmap(pixmap)  # (a click: nothing moved)
                return True
            self.preview.setPixmap(moved)  # (shown until the new drawing is there)
            self._moved = moved
            self._pan_to(dx, dy)
            return True
        return False

    def _pan_to(self, dx: int, dy: int):
        """Draw the preview moved by the drag (``dx``, ``dy`` pixels), its
        centre kept inside the area."""
        from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform,  # pylint: disable=import-outside-toplevel
                               QgsPointXY)
        settings, extent = self._drawn_settings, self._extent()
        if settings is None or not extent:
            return
        centre = settings.extent().center()
        step = settings.mapUnitsPerPixel()
        moved = QgsPointXY(centre.x() - dx * step, centre.y() + dy * step)
        try:
            point = QgsCoordinateTransform(settings.destinationCrs(), QgsCoordinateReferenceSystem("EPSG:3857"),
                                           self.dialog.project).transform(moved)
        except Exception:  # noqa: BLE001 - the preview stays where it was
            self._render_preview()
            return
        xmin, ymin, xmax, ymax = extent
        self._pan = QgsPointXY(min(max(point.x(), xmin), xmax), min(max(point.y(), ymin), ymax))
        self._pan_key = self._view_key()
        self._preview_timer.stop()
        self._draw(self._pan)

    def _view_key(self):
        return (tuple(self._extent() or ()), tuple(layer.id() for layer in self.published_layers()))

    def _panned(self):
        """The centre the preview was dragged to, while the area and the
        layers are the same."""
        if self._pan is not None and self._pan_key != self._view_key():
            self._pan = None
        return self._pan

    def _preview_size(self) -> QSize:
        """The preview's drawing size: the label's inside (the frame left out)."""
        rect = self.preview.contentsRect()
        return QSize(max(PREVIEW_MIN.width(), rect.width()), max(PREVIEW_MIN.height(), rect.height()))

    # -- reading the window's settings ------------------------------------------------
    def refresh(self):
        """Show the window's current settings."""
        dialog = self.dialog
        self._updating = True
        try:
            self.title.setText(dialog.e_title.text())
            self._fill_layers()
            mode = dialog.profile.view.extent_mode
            self.area.blockSignals(True)
            fixed = self.area.findData("fixed")
            if mode == "fixed" and fixed < 0:
                self.area.addItem(tr("A drawn or frozen area (advanced view)"), "fixed")
            elif mode != "fixed" and fixed >= 0:
                self.area.removeItem(fixed)
            self.area.setCurrentIndex(max(0, self.area.findData(mode)))
            self.area.blockSignals(False)
            self._fill_area_layers()
            factor, zoom = self._factor(), dialog.e_max_zoom.value()
            if zoom_for_scale(factor, SCALES[self.zoom.value()]) != zoom:  # (a scale of this zoom stays)
                same = [i for i, scale in enumerate(SCALES) if zoom_for_scale(factor, scale) == zoom]
                near = nearest_index(scale_of_zoom(factor, zoom))
                self.zoom.setValue(near if near in same or not same else same[0])
            auto, _found = dialog.project.readBoolEntry(AUTO_SCOPE, AUTO_KEY, bool(getattr(dialog, "new_settings", False)))
            auto = auto and self._auto_zooms == self._zooms()
            self.auto.setChecked(auto)
            self.zoom.setEnabled(not auto)
            (self.bg_osm if dialog.b_kind.currentData() == "protomaps" else self.bg_none).setChecked(True)
            self.folder.setText(dialog.o_dir.text())
        finally:
            self._updating = False
        self._show_area()
        # Showing changes nothing: only new settings get their first choice here.
        if self.auto.isChecked() and self._auto_pending:
            self.apply_auto()
        else:
            self._show_zoom()
        self.update_buttons()
        self._show_advanced()

    def _fill_layers(self):
        dialog = self.dialog
        dialog._store_layer_fields()  # pylint: disable=protected-access
        self.layers.blockSignals(True)
        self.layers.setRowCount(0)
        for item in self._ordered_items():
            layer_id = item.data(0, dialog.LAYER_ROLE)
            layer = dialog.project.mapLayer(layer_id)
            if layer is None:
                continue
            row = self.layers.rowCount()
            self.layers.insertRow(row)
            name = QTableWidgetItem(layer.name())
            name.setData(Qt.ItemDataRole.UserRole, layer_id)
            name.setIcon(item.icon(0))
            name.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.layers.setItem(row, 0, name)
            shown = QTableWidgetItem()
            shown.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            shown.setCheckState(item.checkState(dialog.COL_PUBLISH))
            self.layers.setItem(row, 1, shown)
            info = QTableWidgetItem()
            config = dialog.layer_configs.get(layer_id)
            if isinstance(layer, QgsRasterLayer) or layer.type() != QgsMapLayer.LayerType.VectorLayer:
                info.setFlags(Qt.ItemFlag.NoItemFlags)
                info.setToolTip(tr("An image layer: nothing to show when clicked"))
            else:
                info.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                info.setCheckState(CHECKED if config is not None and config.popup_fields else UNCHECKED)
            self.layers.setItem(row, 2, info)
        self.layers.blockSignals(False)

    def _ordered_items(self):
        """The layer rows of the advanced layer list, top to bottom (as in QGIS)."""
        out = []

        def walk(parent):
            for index in range(parent.childCount()):
                child = parent.child(index)
                if child.data(0, self.dialog.LAYER_ROLE):
                    out.append(child)
                walk(child)
        walk(self.dialog.tree.invisibleRootItem())
        return out

    def _fill_area_layers(self):
        dialog = self.dialog
        current = dialog.profile.view.extent_layer
        self.area_layer.blockSignals(True)
        self.area_layer.clear()
        for item in self._ordered_items():
            layer = dialog.project.mapLayer(item.data(0, dialog.LAYER_ROLE))
            if layer is not None:
                self.area_layer.addItem(layer.name(), layer.id())
        self.area_layer.setCurrentIndex(max(0, self.area_layer.findData(current)))
        self.area_layer.setVisible(self.area.currentData() == "layer")
        self.area_layer.blockSignals(False)

    def _show_area(self):
        dialog = self.dialog
        try:
            extent = dialog._current_extent_3857()  # pylint: disable=protected-access
        except Exception:  # noqa: BLE001 - shown as unknown
            extent = None
        if not extent:
            self.area_info.setText(tr("The map view when the map is made.") if self.area.currentData() == "canvas"
                                   else tr("Choose a layer."))
            return
        from ..publishing.raster_tiles import count_tiles  # pylint: disable=import-outside-toplevel
        width, height, _ = dialog._extent_size_km(extent)  # pylint: disable=protected-access
        tiles = count_tiles(extent, dialog.e_min_zoom.value(), dialog.e_max_zoom.value())
        self.area_info.setText(tr("About {w:.1f} × {h:.1f} km, {tiles} tiles.").format(
            w=width, h=height, tiles=f"{tiles:,}".replace(",", " ")))

    def _factor(self) -> float:
        """QGIS scale of web zoom 0 for this project and area (as the export converts)."""
        from qgis.core import QgsRectangle  # pylint: disable=import-outside-toplevel
        from ..publishing.zoom_load import zoom_scale_factor  # pylint: disable=import-outside-toplevel
        extent = self._extent()
        box = QgsRectangle(*extent) if extent else QgsRectangle(0, 0, 0, 0)
        try:
            return zoom_scale_factor(self.dialog.project, box)
        except Exception:  # noqa: BLE001
            from ..core.fidelity.zoom import WEB_MERCATOR_TOP_SCALE  # pylint: disable=import-outside-toplevel
            return WEB_MERCATOR_TOP_SCALE

    def _extent(self):
        try:
            return self.dialog._current_extent_3857()  # pylint: disable=protected-access
        except Exception:  # noqa: BLE001 - shown as unknown
            return None

    def published_layers(self):
        """The layers on the map, top first."""
        dialog = self.dialog
        out = []
        for item in self._ordered_items():
            if item.checkState(dialog.COL_PUBLISH) == CHECKED:
                layer = dialog.project.mapLayer(item.data(0, dialog.LAYER_ROLE))
                if layer is not None:
                    out.append(layer)
        return out

    def _show_zoom(self, preview: bool = True):
        dialog = self.dialog
        zoom = dialog.e_max_zoom.value()
        factor = self._factor()
        chosen = SCALES[self.zoom.value()]
        # The slider's scale while it gives this zoom (1:1 000, not the zoom's exact 1:564).
        shown = chosen if zoom_for_scale(factor, chosen) == zoom else scale_of_zoom(factor, zoom)
        text = tr("Visitors can zoom in to {scale} (web zoom {z}); the map opens showing the whole "
                  "area.").format(scale=nice(shown), z=zoom)
        if self.auto.isChecked() and self._reasons:
            text += " " + tr("Chosen because {}.").format("; ".join(self._reasons))
        self.zoom_info.setText(text)
        if preview:
            self._preview_timer.start()

    def _zooms(self):
        return self.dialog.e_min_zoom.value(), self.dialog.e_max_zoom.value()

    def settings_loaded(self, new: bool, automatic: bool = True):
        """The window's zooms as loaded are the automatic ones (if it is on);
        ``new`` settings get the automatic choice when first shown. Not
        ``automatic``: zooms from elsewhere (a settings file, a preset), shown
        with "Choose automatically" unticked and kept."""
        self._auto_zooms = self._zooms() if automatic else None
        self._auto_pending = new

    def apply_auto(self):
        """The recommended detail for the layers on the map and the area
        (measured in the background; applied when done)."""
        self._measure(auto=True)

    def _apply_recommended(self, scale: float, reasons):
        dialog = self.dialog
        factor = self._factor()
        self._reasons = reasons
        self._updating = True
        try:
            self.zoom.setValue(nearest_index(scale))
        finally:
            self._updating = False
        dialog.e_max_zoom.setValue(zoom_for_scale(factor, scale))
        self._fit_min_zoom()
        self._auto_zooms, self._auto_pending = self._zooms(), False
        self._show_zoom(preview=False)
        self._show_area()

    def _auto_toggled(self, on):
        self.zoom.setEnabled(not on)
        if self._updating:
            return
        self.dialog.project.writeEntryBool(AUTO_SCOPE, AUTO_KEY, on)
        if on:
            self.apply_auto()
        else:
            self._reasons = []
            self._show_zoom()

    def _render_preview(self):
        """The project's own map (the layers on the map) at the chosen scale."""
        if not self.isVisible():
            return
        if self._panned() is not None:
            self._preview_timer.stop()
            self._draw(self._pan)  # (dragged: no measuring for the centre)
        else:
            self._measure(auto=False)

    def _measure(self, auto: bool):
        """Measure the layers in the background (``auto``: the recommended
        scale too), then draw the preview where they have most detail."""
        from qgis.core import QgsApplication, QgsRectangle  # pylint: disable=import-outside-toplevel
        self._preview_timer.stop()
        self.stop_background(wait=False)
        extent = self._extent()
        published = self.published_layers()
        key = self._sample_key(extent, published)
        if extent and self._sample is not None and self._sample[0] == key:
            # Read already (this area, these layers): worked out at once.
            factor = self._factor()
            recommended, reasons, centre = measure_sample(
                self._sample[1], QgsRectangle(*extent), factor, self.dialog.e_min_zoom.value(), auto,
                scale_of_zoom(factor, self.dialog.e_max_zoom.value()), self._preview_size())
            self._show_busy()
            self._use_measure(auto, recommended, reasons, centre)
            return
        layers = snapshot(published)
        if not extent or not layers:
            if auto:  # nothing to measure: the default recommendation
                self._apply_recommended(5000.0, [])
            self.preview.setPixmap(QPixmap())
            self.preview.setText(self._nothing_to_preview())
            self._show_busy()
            return
        factor = self._factor()
        scale = scale_of_zoom(factor, self.dialog.e_max_zoom.value())
        task = MeasureTask(layers, QgsRectangle(*extent), factor, self.dialog.e_min_zoom.value(),
                           self.dialog.project.transformContext(), auto, scale, self._preview_size(), self._measured)
        task.key = key
        self._measure_task = task
        if auto:
            self.zoom_info.setText(tr("Measuring the layers to choose how close visitors can zoom…"))
        if self.preview.pixmap() is None or self.preview.pixmap().isNull():
            self.preview.setText(tr("Drawing the preview…"))
        self._show_busy()
        self._tasks.add(task)
        QgsApplication.taskManager().addTask(task)

    def _measured(self, task, ok: bool):
        self._tasks.discard(task)
        if task is not self._measure_task:
            return  # replaced by a newer one
        self._measure_task = None
        if not ok:
            self._show_busy()
            if task.auto:
                self._show_zoom(preview=False)
            return
        if task.sample is not None:
            self._sample = (task.key, task.sample)
        self._use_measure(task.auto, task.recommended, task.reasons, task.centre)

    def _sample_key(self, extent, layers):
        """What a sample of the layers was read for: the area and the layers
        (with their scale ranges)."""
        return (tuple(extent or ()), tuple((layer.id(), layer.minimumScale() if layer.hasScaleBasedVisibility()
                                            else 0.0) for layer in layers))

    def _use_measure(self, auto, recommended, reasons, centre):
        if auto and recommended is not None:
            self._apply_recommended(recommended, reasons)
            # The reasons take lines from the preview: its size now, not after
            # the drawing has started (a heavy project would draw it twice).
            from qgis.PyQt.QtCore import QEvent  # pylint: disable=import-outside-toplevel
            QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        panned = self._panned()
        self._draw(centre if panned is None else panned)

    def _draw(self, centre):
        from qgis.core import QgsMapRendererParallelJob, QgsRectangle  # pylint: disable=import-outside-toplevel
        if not self.isVisible():
            self._show_busy()
            return
        extent = self._extent()
        factor = self._factor()
        scale = scale_of_zoom(factor, self.dialog.e_max_zoom.value())
        chosen = SCALES[self.zoom.value()]
        label = chosen if zoom_for_scale(factor, chosen) == self.dialog.e_max_zoom.value() else scale
        settings = preview_settings(self.dialog.project, self.published_layers(),
                                    QgsRectangle(*extent) if extent else None, scale, self._preview_size(), centre)
        if settings is None:
            self.preview.setPixmap(QPixmap())
            self.preview.setText(self._nothing_to_preview())
            self._show_busy()
            return
        if self._preview_job is not None:
            self._preview_job.cancelWithoutBlocking()
        background = settings.backgroundColor()
        settings.setBackgroundColor(QColor(0, 0, 0, 0))  # (put on the background here: see _show_progress)
        job = QgsMapRendererParallelJob(settings)
        settings.setBackgroundColor(background)
        self._preview_job = job
        self._drawn_size = self._preview_size()
        self._drawn_settings = settings
        self._progress_base, self._moved = self._moved, None  # (another scale or place: drawn on the background)

        def done():
            if self._preview_job is job:
                self._progress_timer.stop()
                self._progress_base = None
                if self._drag is None:  # (not while dragging the old picture)
                    self.preview.setPixmap(self._over(None, job.renderedImage()))
                where = tr("where you dragged it") if self._pan is not None else tr("where the area has most detail")
                tip = tr("What visitors see when fully zoomed in ({}), {}.").format(nice(label), where)
                self.preview.setToolTip(tip + "\n" + tr("Drag to look around; double-click to go back."))
                self._preview_job = None
                self._show_busy()
        job.finished.connect(done)
        job.start()
        self._progress_timer.start()
        self._show_busy()

    def _show_progress(self):
        """A drawing still running: what it has drawn so far, over the picture
        shown (the moved one after a drag), as QGIS's own map does."""
        job = self._preview_job
        if job is None or not job.isActive():
            self._progress_timer.stop()
        elif self._drag is None:
            self.preview.setPixmap(self._over(self._progress_base, job.renderedImage()))

    def _over(self, base, image) -> QPixmap:
        """``image`` (drawn on transparent) over ``base`` or the project's
        background colour."""
        shown = QPixmap(image.size())
        shown.fill(self.dialog.project.backgroundColor())
        painter = QPainter(shown)
        if base is not None and not base.isNull() and base.size() == image.size():
            painter.drawPixmap(0, 0, base)
        painter.drawImage(0, 0, image)
        painter.end()
        return shown

    def _nothing_to_preview(self) -> str:
        if not self.published_layers():
            return tr("No layer on the map yet")
        return tr("No area yet: the QGIS map view is used when the map is made") \
            if self.area.currentData() == "canvas" else tr("Choose the area")

    def _show_busy(self):
        self.busy.setVisible(self._measure_task is not None or self._preview_job is not None)

    def stop_background(self, wait: bool = True):
        """Stop measuring and drawing (before an export: nothing else reads
        the layers meanwhile; the view hidden)."""
        self._preview_timer.stop()
        task, self._measure_task = self._measure_task, None
        if task is not None and not task.ended:
            task.cancel()
            if wait:
                task.waitForFinished(10000)
        job, self._preview_job = self._preview_job, None
        if job is not None:
            job.cancelWithoutBlocking()
            if wait:
                job.waitForFinished()
        self._show_busy()

    def wait_for_preview(self, timeout_ms: int = 20000):
        """(Tests, screenshots.) Until the measuring and the preview are done."""
        import time  # pylint: disable=import-outside-toplevel
        if self._preview_timer.isActive() or self._auto_timer.isActive():
            auto = self._auto_timer.isActive()
            self._preview_timer.stop()
            self._auto_timer.stop()
            if auto:
                self._measure(auto=True)
            else:
                self._render_preview()
        end = time.monotonic() + timeout_ms / 1000.0
        while (self._measure_task is not None or self._preview_job is not None) and time.monotonic() < end:
            if self._preview_job is not None:
                self._preview_job.waitForFinished()
            QCoreApplication.processEvents()
            time.sleep(0.01)
        QCoreApplication.processEvents()

    def _show_advanced(self):
        """One line naming the advanced settings this project uses: kept and
        exported, though not shown here."""
        dialog = self.dialog
        used = []
        if dialog.profile.view.extent_mode == "fixed":
            used.append(tr("a drawn area"))
        if getattr(dialog, "p_enabled", None) is not None and dialog.p_enabled.isChecked():
            used.append(tr("the parcel report"))
        if getattr(dialog, "b_xyz", None) is not None and dialog.b_xyz.rowCount():
            used.append(tr("web basemaps"))
        if dialog.d_kind.currentData() not in ("local", None):
            used.append(tr("an online destination (used by Publish, not here)"))
        if getattr(dialog, "i_docs", None) is not None and dialog.i_docs.rowCount():
            used.append(tr("documents"))
        if dialog.e_description.toPlainText().strip():
            used.append(tr("a description"))
        self.advanced_note.setVisible(bool(used))
        if used:
            self.advanced_note.setToolTip(tr("Also uses advanced settings: {} — kept as they are. "
                                             "Click to show them.").format(", ".join(used)))

    def update_buttons(self):
        available = bool(self.dialog._local_map_dir())  # pylint: disable=protected-access
        for button in (self.open_browser, self.open_folder, self.zip):
            button.setEnabled(available)

    # -- writing them ------------------------------------------------------------------
    def _title_edited(self, text):
        dialog = self.dialog
        dialog.e_title.setText(text)
        dialog._title_edited(text)  # pylint: disable=protected-access  (the address follows)
        self.update_buttons()

    def _tree_item(self, layer_id):
        return next((item for item in self.dialog._tree_items()  # pylint: disable=protected-access
                     if item.data(0, self.dialog.LAYER_ROLE) == layer_id), None)

    def _layer_item_changed(self, cell):
        if self._updating:
            return
        dialog = self.dialog
        layer_id = self.layers.item(cell.row(), 0).data(Qt.ItemDataRole.UserRole)
        on = cell.checkState() == CHECKED
        if cell.column() == 1:
            item = self._tree_item(layer_id)
            if item is not None:
                item.setCheckState(dialog.COL_PUBLISH, CHECKED if on else UNCHECKED)
                if on:
                    item.setCheckState(dialog.COL_VISIBLE, CHECKED)
            self._changed_layers_or_area()
        elif cell.column() == 2:
            self.set_information(layer_id, on)
            if on:  # information of a layer not on the map is nowhere to click
                shown = self.layers.item(cell.row(), 1)
                if shown.checkState() != CHECKED:
                    shown.setCheckState(CHECKED)

    def set_information(self, layer_id, on: bool):
        """Popups of ``layer_id``: its visitor fields, or none."""
        from ..publishing.models import LayerConfig, PopupField  # pylint: disable=import-outside-toplevel
        dialog = self.dialog
        layer = dialog.project.mapLayer(layer_id)
        if layer is None:
            return
        dialog._store_layer_fields()  # pylint: disable=protected-access
        config = dialog.layer_configs.setdefault(layer_id, LayerConfig(layer_id))
        if on:
            kept = {p.field: p for p in config.popup_fields}
            config.popup_fields = [kept.get(name) or PopupField(name) for name in visitor_fields(layer)]
        else:
            config.popup_fields = []
        # The Interaction tab shows the layer settings again (its table held the old ones).
        dialog.current_layer_id = None
        try:
            dialog._fill_interaction_layers()  # pylint: disable=protected-access
        except Exception:  # noqa: BLE001 - it fills itself when shown
            pass

    def _use_visible_layers(self):
        self.dialog.publish_visible_layers()
        self.refresh()
        self._changed_layers_or_area()

    def _area_changed(self, *_):
        if self._updating:
            return
        dialog = self.dialog
        mode = self.area.currentData()
        self.area_layer.setVisible(mode == "layer")
        if mode == "layer":
            layer = dialog.project.mapLayer(self.area_layer.currentData() or "")
            if layer is not None:
                dialog.e_extent_layer.setLayer(layer)
        if mode != dialog.profile.view.extent_mode:
            dialog.e_extent_mode.setCurrentIndex(max(0, dialog.e_extent_mode.findData(mode)))
        self._fit_min_zoom()
        if self.auto.isChecked():  # (the automatic choice follows in a moment)
            self._auto_zooms = self._zooms()
        self._show_area()
        self._changed_layers_or_area()

    def _changed_layers_or_area(self):
        if self.auto.isChecked():
            self._auto_timer.start()
        else:
            self._preview_timer.start()

    def _zoom_changed(self, index):
        if self._updating:
            return
        self.dialog.e_max_zoom.setValue(zoom_for_scale(self._factor(), SCALES[index]))
        self._fit_min_zoom()
        self._show_zoom()
        self._show_area()

    def _fit_min_zoom(self):
        """The farthest zoom out: a little beyond the whole area (no tiles of
        the whole country for a town map)."""
        dialog = self.dialog
        try:
            extent = dialog._current_extent_3857()  # pylint: disable=protected-access
        except Exception:  # noqa: BLE001
            extent = None
        if not extent:
            return
        from ..core.fidelity.zoom import fit_zoom  # pylint: disable=import-outside-toplevel
        whole = fit_zoom(extent[2] - extent[0], extent[3] - extent[1], 0, 22)
        dialog.e_min_zoom.setValue(max(0, min(dialog.e_max_zoom.value(), int(math.floor(whole)) - 2)))

    def _background_changed(self, *_):
        if self._updating:
            return
        kind = "protomaps" if self.bg_osm.isChecked() else "none"
        combo = self.dialog.b_kind
        combo.setCurrentIndex(max(0, combo.findData(kind)))

    def _folder_edited(self, text):
        self.dialog.o_dir.setText(text)
        self.update_buttons()

    def _browse(self):
        start = self.folder.text().strip() or os.path.dirname(self.dialog.project.fileName())
        path = QFileDialog.getExistingDirectory(self, tr("Save in folder"), start)
        if path:
            self.folder.setText(path)
            self._folder_edited(path)

    # -- actions ----------------------------------------------------------------------------
    def make_map(self) -> bool:
        """Export locally, whatever the advanced view's destination."""
        done = self.dialog.export_locally()
        self.update_buttons()
        if done:
            self.dialog.status.setText(tr("Your web map is ready. Open it in your browser, or open its folder.")
                                       + "  (" + self.dialog._local_map_dir() + ")")  # pylint: disable=protected-access
        return done

    def make_zip(self) -> str:
        """``<map folder>.zip`` next to the map's folder; opens the folder holding it."""
        folder = self.dialog._local_map_dir()  # pylint: disable=protected-access
        if not folder:
            return ""
        base = folder.rstrip(os.sep)
        try:
            release = _current_release_dir(folder)
            if release:  # versions in releases/: only the map's current one
                from ..publishing.web_builder import write_zip  # pylint: disable=import-outside-toplevel
                archive = write_zip(release, base + ".zip")
            else:
                archive = shutil.make_archive(base, "zip", os.path.dirname(base), os.path.basename(base))
        except (OSError, ValueError) as error:  # disk full, write-protected, a file locked
            # (antivirus, OneDrive); ValueError: a file dated before 1980 (ZIP cannot store it)
            try:
                os.remove(base + ".zip")  # (no half-written archive left)
            except OSError:
                pass
            self.dialog.status.setText(tr("The ZIP could not be made: {}").format(error))
            QMessageBox.warning(self, tr("Make a ZIP to send"), tr("The ZIP could not be made:\n{}").format(error))
            return ""
        self.dialog.status.setText(tr("ZIP ready: {}").format(archive))
        from qgis.PyQt.QtCore import QUrl  # pylint: disable=import-outside-toplevel
        from qgis.PyQt.QtGui import QDesktopServices  # pylint: disable=import-outside-toplevel
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(archive)))
        return archive
