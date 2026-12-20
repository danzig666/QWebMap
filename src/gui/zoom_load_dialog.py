"""
Speed of the web map when zoomed out (Publish window, Map tab: *Speed when
zoomed out…*, and before an export): which layers make the web map slow
when the whole area is on screen, and from which map scale their features,
or only their labels, are worth drawing.

In plain words, for people who do not think in tiles and zoom levels:

* the first page asks one question, *What should visitors see when zoomed
  out?* (leave it as it is, balanced, as fast as possible), shows how much a
  visitor loads at once now and after, and lists what the answer changes;
* *Choose layer by layer…* shows every layer: why it is slow or fine, from
  which scale it appears, whether it is drawn lighter (merged or as a
  picture) until a scale, and from which scale its labels appear. A slider
  suggests them again, from "show more" to "faster map".

Scales are shown as QGIS shows them (1:18 000); the zoom levels behind them
are in the tooltips. What differs from the layers' settings now is applied
with one click (``chosen``, ``chosen_modes``).
"""

import copy

from qgis.PyQt.QtCore import QCoreApplication, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QGuiApplication, QPainter
from qgis.core import QgsSettings
from qgis.PyQt.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog,
                                 QDialogButtonBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                                 QPushButton, QRadioButton, QScrollArea, QSlider, QStackedWidget,
                                 QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..publishing import zoom_load
from .layer_search import matches
from .scale_range import scale_text

COL_LAYER, COL_WHY, COL_FROM, COL_MODE, COL_LABELS = range(5)
COLUMNS = 5
RED, GREEN, GREY = "#c0392b", "#1e8449", "#666666"
FAST = len(zoom_load.SPEEDS) - 1


def tr(text: str) -> str:
    return QCoreApplication.translate("ZoomLoad", text)


def size_text(nbytes: float) -> str:
    if nbytes >= 1024 * 1024:
        return f"{nbytes / 1024 / 1024:.1f} MB"
    return f"{max(1, round(nbytes / 1024))} KB"


NAME_CHARS = 60  # a longer layer name is cut ("…"), the whole in its tooltip


def short_name(name: str, limit: int = NAME_CHARS) -> str:
    return name if len(name) <= limit else name[:limit - 1].rstrip() + "…"


def count_text(value: float) -> str:
    return f"{int(round(value)):,}".replace(",", " ")


def kind_text(kind: str, count: float) -> str:
    """"40 000 areas", "1 line"."""
    one = {"polygon": tr("area"), "line": tr("line"), "point": tr("point")}.get(kind, tr("feature"))
    many = {"polygon": tr("areas"), "line": tr("lines"), "point": tr("points")}.get(kind, tr("features"))
    return f"{count_text(count)} {one if int(round(count)) == 1 else many}"


class _ScalePick(QComboBox):
    """A zoom chosen as its map scale: "1:18 000". The lowest zoom is the
    ``first`` text ("Always", "With the layer"): no limit."""

    def __init__(self, zoom: int, low: int, high: int, factor: float, first: str, suggested=None):
        super().__init__()
        self.factor, self.low = factor, low
        self.addItem(first, low)
        for value in range(low + 1, high + 1):
            text = tr("from {}").format(scale_text(zoom_load.scale_for_zoom(factor, value)))
            if suggested is not None and value == suggested:
                text += "  " + tr("(suggested)")
            self.addItem(text, value)
            self.setItemData(self.count() - 1, tr("Zoom level {}").format(value), Qt.ItemDataRole.ToolTipRole)
        self.set_zoom(zoom)

    def zoom(self) -> int:
        return int(self.currentData())

    def set_zoom(self, zoom: int) -> None:
        self.setCurrentIndex(max(0, self.findData(max(self.low, int(zoom)))))

    def scale(self) -> float:
        """The scale the layer is hidden beyond; 0 at the lowest zoom (no limit)."""
        return 0.0 if self.zoom() <= self.low else zoom_load.scale_for_zoom(self.factor, self.zoom())


class _ModePick(QWidget):
    """How a layer is drawn zoomed out: "[Merged ▾] until [1:9 000 ▾]"."""

    def __init__(self, modes, mode: str, below: int, low: int, high: int, factor: float, on_change):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        self.mode = QComboBox()
        names = {"full": tr("Every single feature"), "merged": tr("Merged together"), "image": tr("As a picture")}
        tips = {"full": tr("Nothing is simplified: wherever the layer is shown (see Appears), every feature "
                           "is loaded and drawn one by one (the heaviest)"),
                "merged": tr("The features of one style are joined into one shape while zoomed out: far "
                             "less to load, the same look for plain fills. No inner outlines and no "
                             "click on a single feature there"),
                "image": tr("QGIS draws the layer as a picture while zoomed out: exactly the QGIS look, "
                            "nothing to click there")}
        for key in modes:
            self.mode.addItem(names[key], key)
            self.mode.setItemData(self.mode.count() - 1, tips[key], Qt.ItemDataRole.ToolTipRole)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.until = QComboBox()
        for value in range(max(1, low + 1), max(low + 1, high) + 1):
            self.until.addItem(tr("until {}").format(scale_text(zoom_load.scale_for_zoom(factor, value))), value)
            self.until.setItemData(self.until.count() - 1, tr("Below zoom level {}").format(value),
                                   Qt.ItemDataRole.ToolTipRole)
        self.until.setToolTip(tr("Zoomed in to this scale and closer, every feature is drawn (and can be clicked)"))
        self.set_below(below)
        for signal in (self.mode.currentIndexChanged, self.until.currentIndexChanged):
            signal.connect(lambda *_: self._sync())
            signal.connect(lambda *_: on_change())
        layout.addWidget(self.mode)
        layout.addWidget(self.until)
        self._sync()

    def set_below(self, below) -> None:
        last = self.until.itemData(self.until.count() - 1)
        first = self.until.itemData(0)
        self.until.setCurrentIndex(max(0, self.until.findData(max(first, min(last, int(below or last))))))

    def _sync(self):
        self.until.setVisible(self.mode.currentData() != "full")

    def value(self):
        """(mode, below zoom or None)."""
        mode = self.mode.currentData()
        return (mode, int(self.until.currentData())) if mode != "full" else ("full", None)


class LoadBars(QWidget):
    """Now and after: how much a visitor loads at once when zoomed out."""

    def __init__(self):
        super().__init__()
        self.now = self.after = 0.0
        self.setMinimumHeight(48)

    def set_values(self, now: float, after: float) -> None:
        self.now, self.after = float(now), float(after)
        self.update()

    def texts(self):
        now = tr("{} to load at once").format(size_text(self.now))
        if self.after >= self.now * 0.95:
            return now, tr("{}: no lighter").format(size_text(self.after))
        return now, tr("{}: {}× lighter").format(size_text(self.after),
                                                 max(2, int(round(self.now / max(1.0, self.after)))))

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        metrics = self.fontMetrics()
        names = (tr("Now"), tr("After"))
        texts = self.texts()
        left = max(metrics.horizontalAdvance(name) for name in names) + 10
        room = max(40.0, self.width() - left - max(metrics.horizontalAdvance(text) for text in texts) - 16)
        top = max(self.now, self.after, 1.0)
        for row, (name, value, text, colour) in enumerate(zip(
                names, (self.now, self.after), texts,
                (RED if self.now >= zoom_load.HEAVY_BYTES else GREEN,
                 RED if self.after >= zoom_load.HEAVY_BYTES * 1.5 else GREEN))):
            y = 2 + row * 23
            painter.setPen(self.palette().windowText().color())
            painter.drawText(QRectF(0, y, left, 20), int(Qt.AlignmentFlag.AlignVCenter), name)
            length = max(6.0, room * value / top)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colour))
            painter.drawRoundedRect(QRectF(left, y + 3, length, 14), 3, 3)
            painter.setPen(self.palette().windowText().color())
            painter.drawText(QRectF(left + length + 8, y, self.width(), 20), int(Qt.AlignmentFlag.AlignVCenter), text)


SPEED_KEY = "QWebMap/zoomLoadSpeed"


def speed_names():
    return [tr("Show the most"), tr("Show more"), tr("Balanced"), tr("Faster"), tr("Fastest")]


def _title(text: str, scale: float = 1.2) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    font.setPointSizeF(font.pointSizeF() * scale)
    label.setFont(font)
    label.setWordWrap(True)
    return label


class ZoomLoadDialog(QDialog):
    """The estimate in plain words. After accept: ``chosen()`` ({layer id:
    (min scale or None, labels min scale or None)}) and ``chosen_modes()``
    ({layer id: (mode, below zoom or None)}) of what differs from now."""

    def __init__(self, parent, loads, factor: float, zooms):
        super().__init__(parent)
        self.loads, self.factor, self.zooms = list(loads), factor, (int(zooms[0]), int(zooms[1]))
        try:
            speed = int(QgsSettings().value(SPEED_KEY, zoom_load.BALANCED))
        except (TypeError, ValueError):
            speed = zoom_load.BALANCED
        speed = max(0, min(FAST, speed))
        self._updating = False
        # What each answer of the first page would load ("as it is" is now).
        self._answer_bytes = {}
        mine = self.loads  # (as given, they hold the suggestion of the speed set last)
        for answer in (zoom_load.BALANCED, FAST):
            if answer != speed:
                self.loads = copy.deepcopy(mine)
                zoom_load.resuggest(self.loads, self.zooms[1], answer)
            self._answer_bytes[answer] = self._worst(self._suggested_state())[1]
            self.loads = mine
        self.preset = speed  # a speed (index), "as-is" or "custom"
        self.setWindowTitle(tr("Speed of the web map when zoomed out"))
        layout = QVBoxLayout(self)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.pages.addWidget(self._question_page())
        self.pages.addWidget(self._layers_page())
        row = QHBoxLayout()
        note = QLabel(tr("Only the web map changes. Your QGIS project stays as it is."))
        note.setStyleSheet(f"color:{GREY}")
        row.addWidget(note, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = buttons.addButton(tr("Apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)
        layout.addLayout(row)
        self._fill_rows()
        self._changed(by_hand=False)
        self.speed.valueChanged.connect(self._speed_changed)
        self.show_layers(False)
        owner = self.parentWidget()
        if owner is not None:  # centred over the Publish window
            centre = owner.frameGeometry().center()
            self.move(centre.x() - self.width() // 2, centre.y() - self.height() // 2)

    # ------------------------------------------------------------------ the first page: one question
    def _question_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.verdict = QFrame()
        verdict_layout = QVBoxLayout(self.verdict)
        self.verdict_title = _title("")
        self.verdict_text = QLabel()
        self.verdict_text.setWordWrap(True)
        verdict_layout.addWidget(self.verdict_title)
        verdict_layout.addWidget(self.verdict_text)
        layout.addWidget(self.verdict)
        layout.addWidget(_title(tr("What should visitors see when zoomed out?"), 1.05))
        self.answers = QButtonGroup(self)
        self.answer_buttons, self.answer_cards, self.answer_sizes = {}, {}, {}
        for key, name, text in (
                ("as-is", tr("Leave it as it is"), tr("Nothing changes.")),
                (zoom_load.BALANCED, tr("Balanced  (recommended)"),
                 tr("Small things appear as the visitor zooms in, once they are big enough to see.")),
                (FAST, tr("As fast as possible"),
                 tr("Only the big picture until the visitor zooms in close.")),
                ("custom", tr("My own choice"), tr("As set layer by layer."))):
            card = QFrame()
            card.setObjectName("answer")
            card_layout = QHBoxLayout(card)
            radio = QRadioButton()
            self.answers.addButton(radio)
            card_layout.addWidget(radio)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            texts.addWidget(QLabel(f"<b>{name}</b>"))
            sub = QLabel(text)
            sub.setStyleSheet(f"color:{GREY}")
            sub.setWordWrap(True)
            texts.addWidget(sub)
            card_layout.addLayout(texts, 1)
            size = QLabel()
            size.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            size.setToolTip(tr("About how much a visitor's browser loads at once for the heaviest view "
                               "of the map (all layers together)"))
            card_layout.addWidget(size)
            card.mousePressEvent = lambda _event, r=radio: r.click()
            radio.clicked.connect(lambda _on, k=key: self.set_answer(k))
            self.answer_buttons[key], self.answer_cards[key], self.answer_sizes[key] = radio, card, size
            layout.addWidget(card)
        self.changes_title = _title("", 1.05)
        self.more = QPushButton(tr("Choose layer by layer…"))
        self.more.setFlat(True)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setStyleSheet("QPushButton{color:palette(link);text-decoration:underline;text-align:left;"
                                "border:none;padding:2px 0}")
        self.more.setToolTip(tr("Every layer: when it appears, whether it is drawn merged or as a picture "
                                "until a scale, and when its labels appear"))
        self.more.clicked.connect(lambda: self.show_layers(True))
        title_row = QHBoxLayout()
        title_row.addWidget(self.changes_title, 1)
        title_row.addWidget(self.more)
        layout.addLayout(title_row)
        self.changes_label = QLabel()
        self.changes_label.setWordWrap(True)
        self.changes_label.setTextFormat(Qt.TextFormat.RichText)
        self.changes_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.changes_label)
        scroll.setMinimumHeight(110)
        layout.addWidget(scroll, 1)
        return page

    # ------------------------------------------------------------------ the second page: layer by layer
    def _layers_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        top = QHBoxLayout()
        self.back = QPushButton(tr("◀ Back"))
        self.back.setToolTip(tr("Back to the simple question (what is set here is kept)"))
        self.back.clicked.connect(lambda: self.show_layers(False))
        top.addWidget(self.back)
        top.addWidget(_title(tr("When does each layer appear as the visitor zooms in?")), 1)
        layout.addLayout(top)
        intro = QLabel(tr(
            "When a visitor sees the whole area, thousands of tiny things are loaded but cannot be told "
            "apart. Let them appear as the visitor zooms in, or draw the layer lighter until then. Zoomed "
            "in, everything is always shown."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        speed_row = QHBoxLayout()
        speed_row.addWidget(QLabel(tr("<b>Suggest for me:</b>")))
        speed_row.addWidget(QLabel(tr("show more")))
        self.speed = QSlider(Qt.Orientation.Horizontal)
        self.speed.setRange(0, FAST)
        self.speed.setPageStep(1)
        self.speed.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.speed.setFixedWidth(220)
        self.speed.setValue(self.preset if isinstance(self.preset, int) else zoom_load.BALANCED)
        self.speed.setToolTip(tr(
            "Faster map: small features and crowded labels appear only when zoomed in closer (less to "
            "load and draw zoomed out). Show more: more is shown zoomed out. Zoomed in, everything is "
            "shown either way. Moving it suggests every layer again (what was set by hand is replaced)."))
        speed_row.addWidget(self.speed)
        speed_row.addWidget(QLabel(tr("faster map")))
        self.speed_name = QLabel()
        speed_row.addSpacing(8)
        speed_row.addWidget(self.speed_name)
        speed_row.addStretch(1)
        self.find = QLineEdit()
        self.find.setClearButtonEnabled(True)
        self.find.setPlaceholderText(tr("Find a layer…"))
        self.find.setMaximumWidth(220)
        self.find.setToolTip(tr("Shows the layers whose name contains this text (upper or lower case, "
                                "accents not needed); hidden rows keep their settings"))
        self.find.textChanged.connect(self._filter_rows)
        speed_row.addWidget(self.find)
        layout.addLayout(speed_row)
        self.bars = LoadBars()
        layout.addWidget(self.bars)
        self.table = QTableWidget(len(self.loads), COLUMNS)
        self.table.setHorizontalHeaderLabels([tr("Layer"), tr("Why"), tr("Appears"),
                                              tr("How it is drawn"), tr("Its labels appear")])
        self.table.horizontalHeaderItem(COL_WHY).setToolTip(tr(
            "Slow: zoomed out, the layer puts more on the screen at once than is worth loading and drawing"))
        self.table.horizontalHeaderItem(COL_FROM).setToolTip(tr(
            "Hidden while the map shows more than this scale; shown once the visitor zooms in to it or closer"))
        self.table.horizontalHeaderItem(COL_MODE).setToolTip(tr(
            "How the layer is drawn at the scales it is shown at (see Appears). Every single feature, or, to "
            "keep a heavy layer visible when zoomed out, drawn lighter until a scale: merged (the "
            "features of one style joined) or as a picture drawn by QGIS. Zoomed in to that scale and "
            "closer, every feature is drawn"))
        self.table.horizontalHeaderItem(COL_LABELS).setToolTip(tr(
            "Only the labels are hidden while the map shows more than this scale; the layer itself is "
            "still drawn there"))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet(f"color:{GREY}")
        layout.addWidget(self.summary)
        return page

    def show_layers(self, on: bool) -> None:
        """The layer-by-layer page (or the simple question)."""
        self.pages.setCurrentIndex(1 if on else 0)
        width, height = (1000, 620) if on else (820, 640)
        if on:
            header = self.table.horizontalHeader()
            width = max(width, sum(header.sectionSize(c) for c in range(COLUMNS)) + 60)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            width, height = min(width, area.width() - 40), min(height, area.height() - 60)
        self.resize(width, max(height, self.minimumSizeHint().height()))

    # ------------------------------------------------------------------ rows
    def _why(self, load):
        """(slow, the reason in plain words)."""
        start = load.shown_from
        what = kind_text(load.kind, load.features)
        if not load.draws_features:
            what = tr("labels only")
        if load.suggested_from is not None:
            scale = scale_text(zoom_load.scale_for_zoom(self.factor, load.suggested_from))
            reason = tr("a solid blot until {}") if load.kind == "point" else tr("too small to see until {}")
            return True, f"{what}:<br>" + reason.format(scale)
        if load.mode_suggested():
            return True, tr("{}:<br>a lot to load at once when zoomed out").format(what)
        if load.suggested_labels_from is not None:
            labels = load.label_count(load.labels_from)
            return True, tr("{} labels at once,<br>about {}% of them fit").format(
                count_text(labels), max(1, int(round(load.labels_shown(load.labels_from) * 100))))
        if load.heavy(start):
            return True, tr("{}:<br>heavy, but worth seeing").format(what)
        return False, what

    def _suggested_state(self):
        """{layer id: (appears from zoom, (mode, below), labels from zoom or
        None)} as suggested now (where nothing is suggested: as it is)."""
        state = {}
        for load in self.loads:
            start = load.suggested_from if load.suggested_from is not None else load.shown_from
            mode = (load.suggested_mode, load.suggested_mode_below) if load.mode_suggested() \
                else (load.zoomed_out, load.zoomed_out_below)
            labels = None
            if load.labels and load.label_share > 0:
                labels = load.suggested_labels_from if load.suggested_labels_from is not None else load.labels_from
            state[load.layer_id] = (start, mode, labels)
        return state

    def _current_state(self):
        return {load.layer_id: (load.shown_from, (load.zoomed_out, load.zoomed_out_below),
                                load.labels_from if load.labels and load.label_share > 0 else None)
                for load in self.loads}

    def _fill_rows(self) -> None:
        """The table's rows, with the suggestions of the speed now."""
        self._updating = True
        low, high = self.zooms
        self.picks = {}
        state = self._suggested_state()
        for row, load in enumerate(self.loads):
            for column in (COL_WHY, COL_FROM, COL_MODE, COL_LABELS):
                self.table.removeCellWidget(row, column)
            item = QTableWidgetItem(short_name(load.name))
            item.setToolTip(load.name)
            item.setData(Qt.ItemDataRole.UserRole, load.name)  # the whole name, for the search
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self.table.setItem(row, COL_LAYER, item)
            slow, reason = self._why(load)
            why = QLabel("<span style='color:{}'>● {}</span>&nbsp; {}".format(
                RED if slow else GREEN, tr("Slow") if slow else tr("Fine"), reason))
            why.setContentsMargins(6, 0, 10, 0)
            count, size = load.drawn(load.shown_from)
            why.setToolTip(tr("Zoomed out as far as it is shown now (zoom level {}): {} at once, about {}").format(
                load.shown_from, kind_text(load.kind, count), size_text(size)))
            self.table.setCellWidget(row, COL_WHY, why)
            start, (mode, below), labels = state[load.layer_id]
            picks = {}
            if load.draws_features:
                picks["features"] = _ScalePick(start, low, high, self.factor, tr("always"), load.suggested_from)
                picks["mode"] = _ModePick(load.modes(), mode, below or load.suggested_from or high, low, high, self.factor, self._changed)
                if load.kind == "polygon" and load.merge_note:
                    note = tr("A picture suits it better than merging: {}").format(load.merge_note)
                    index = picks["mode"].mode.findData("merged")
                    if index >= 0:
                        picks["mode"].mode.setItemData(index, note, Qt.ItemDataRole.ToolTipRole)
                self.table.setCellWidget(row, COL_FROM, self._cell(picks["features"]))
                self.table.setCellWidget(row, COL_MODE, picks["mode"])
            if labels is not None:
                picks["labels"] = _ScalePick(labels, low, high, self.factor, tr("with the layer"),
                                             load.suggested_labels_from)
                self.table.setCellWidget(row, COL_LABELS, self._cell(picks["labels"]))
            else:
                none = QLabel(tr("no labels") if not load.labels else tr("no label texts"))
                none.setStyleSheet("color:#999")
                none.setContentsMargins(8, 0, 8, 0)
                self.table.setCellWidget(row, COL_LABELS, none)
            for name in ("features", "labels"):
                if name in picks:
                    picks[name].currentIndexChanged.connect(lambda *_: self._changed())
            self.picks[load.layer_id] = picks
        self._updating = False
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        header = self.table.horizontalHeader()
        for column in (COL_WHY, COL_FROM, COL_MODE, COL_LABELS):
            widths = [self.table.cellWidget(row, column).sizeHint().width() + 12
                      for row in range(self.table.rowCount()) if self.table.cellWidget(row, column) is not None]
            if column == COL_MODE:  # (room for "until …" when a layer is set to merged later)
                widths = [pick["mode"].mode.sizeHint().width() + pick["mode"].until.sizeHint().width() + 28
                          for pick in self.picks.values() if "mode" in pick]
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            header.resizeSection(column, max(widths + [header.sectionSize(column)]))
        self._filter_rows(self.find.text())

    @staticmethod
    def _cell(widget) -> QWidget:
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.addWidget(widget)
        return holder

    def _filter_rows(self, text: str) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, COL_LAYER)
            name = (item.data(Qt.ItemDataRole.UserRole) or item.text()) if item else ""
            self.table.setRowHidden(row, bool(text) and not matches(name, text))

    def _set_state(self, state) -> None:
        self._updating = True
        for load in self.loads:
            picks = self.picks.get(load.layer_id, {})
            start, (mode, below), labels = state[load.layer_id]
            if "features" in picks:
                picks["features"].set_zoom(start)
            if "mode" in picks:
                picks["mode"].mode.setCurrentIndex(max(0, picks["mode"].mode.findData(mode)))
                if below:
                    picks["mode"].set_below(below)
            if "labels" in picks and labels is not None:
                picks["labels"].set_zoom(labels)
        self._updating = False

    def state(self):
        """{layer id: (appears from zoom, (mode, below), labels from zoom or
        None)} as the rows are set."""
        state = {}
        for load in self.loads:
            picks = self.picks.get(load.layer_id, {})
            start = picks["features"].zoom() if "features" in picks else load.shown_from
            mode = picks["mode"].value() if "mode" in picks else (load.zoomed_out, load.zoomed_out_below)
            labels = picks["labels"].zoom() if "labels" in picks else None
            state[load.layer_id] = (start, mode, labels)
        return state

    # ------------------------------------------------------------------ answers
    def set_answer(self, key) -> None:
        """An answer of the first page: "as-is", a speed (BALANCED, FAST) or
        "custom" (the rows as they are)."""
        if key == "custom":
            self.preset = "custom"
            self._changed(by_hand=False)
            return
        if key == "as-is":
            self.preset = "as-is"
            self._set_state(self._current_state())
            self._changed(by_hand=False)
            return
        self.speed.setValue(int(key))  # (suggests again when it moves)
        self.preset = int(key)
        QgsSettings().setValue(SPEED_KEY, int(key))
        self._set_state(self._suggested_state())
        self._changed(by_hand=False)

    def _speed_changed(self, value: int) -> None:
        """Suggest every layer again at this speed (remembered for next time)."""
        QgsSettings().setValue(SPEED_KEY, int(value))
        zoom_load.resuggest(self.loads, self.zooms[1], value)
        self.preset = int(value)
        self._fill_rows()
        self._changed(by_hand=False)

    def _changed(self, by_hand: bool = True) -> None:
        """A row was set (``by_hand``) or an answer chosen: the answer shown,
        the numbers and the list of changes."""
        if self._updating:
            return
        if by_hand:
            self.preset = "custom"
        self._show_answer()
        self._update_summary()

    def _show_answer(self) -> None:
        shown = self.preset if self.preset in ("as-is", zoom_load.BALANCED, FAST) else "custom"
        custom = self.answer_cards["custom"]
        if custom.isHidden() == (shown == "custom"):
            custom.setVisible(shown == "custom")
            if self.pages.currentIndex() == 0:  # (one more answer: the page needs the room)
                self.resize(self.width(), max(self.height(), self.minimumSizeHint().height()))
        for key, radio in self.answer_buttons.items():
            radio.setChecked(key == shown)
            self.answer_cards[key].setStyleSheet(
                "QFrame#answer{{background:{};border:1px solid {};border-radius:6px}}".format(
                    "palette(alternate-base)" if key == shown else "palette(base)",
                    "palette(highlight)" if key == shown else "palette(mid)"))
        self.speed_name.setText("<b>{}</b>".format(
            speed_names()[self.speed.value()] if isinstance(self.preset, int)
            else tr("As it is now") if self.preset == "as-is" else tr("My own choice")))

    # ------------------------------------------------------------------ numbers
    def _tile_bytes(self, zoom: int, state) -> float:
        total = 0.0
        for load in self.loads:
            start, mode, labels = state[load.layer_id]
            labels_start = max(start, labels if labels is not None else load.labels_from)
            if zoom >= start:
                total += load.drawn(zoom, *mode)[1]
            if load.labels and zoom >= labels_start:
                total += load.label_bytes.get(zoom, 0)
        return total

    def _worst(self, state):
        """(zoom, bytes) of the heaviest view with the layers in ``state``."""
        low, high = self.zooms
        zoom = max(range(low, high + 1), key=lambda z: self._tile_bytes(z, state))
        return zoom, self._tile_bytes(zoom, state)

    def load_now_after(self):
        """(bytes now, bytes with the rows as set) of the heaviest view."""
        return self._worst(self._current_state())[1], self._worst(self.state())[1]

    def changes(self):
        """What the rows change, in plain words: [(layer name, [parts])]."""
        out = []
        current, state = self._current_state(), self.state()
        for load in self.loads:
            (start, mode, labels), (now_start, now_mode, now_labels) = state[load.layer_id], current[load.layer_id]
            parts = []
            if start != now_start:
                parts.append(tr("always shown") if start <= self.zooms[0] else tr("appears when zoomed in to {}").format(
                    scale_text(zoom_load.scale_for_zoom(self.factor, start))))
            if mode != now_mode:
                if mode[0] == "full":
                    parts.append(tr("every feature drawn again"))
                else:
                    parts.append((tr("drawn merged until {}") if mode[0] == "merged"
                                  else tr("drawn as a picture until {}")).format(
                                      scale_text(zoom_load.scale_for_zoom(self.factor, mode[1]))))
            if labels is not None:
                with_layer, was_with = labels <= start, now_labels <= now_start
                if with_layer and not was_with:
                    parts.append(tr("labels with the layer"))
                elif not with_layer and labels != now_labels:
                    parts.append(tr("labels from {}").format(
                        scale_text(zoom_load.scale_for_zoom(self.factor, labels))))
            if parts:
                out.append((load.name, parts))
        return out

    def _update_summary(self) -> None:
        current = self._current_state()
        now_zoom, now = self._worst(current)
        after_zoom, after = self._worst(self.state())
        self.bars.set_values(now, after)
        slow = [load for load in self.loads if self._why(load)[0]]
        heavy = now >= zoom_load.HEAVY_BYTES or bool(slow)
        self.verdict.setStyleSheet(
            "QFrame{{background:{};border:1px solid {};border-radius:6px}} QLabel{{border:none;"
            "background:transparent;color:#222}}".format(*(("#fdf3dc", "#e0b25c") if heavy else ("#e3f4e6", "#7fbf8a"))))
        if heavy:
            self.verdict_title.setText(tr("Zoomed out, this map would be slow"))
            self.verdict_text.setText(tr(
                "{} of your {} layers have so many small things that a visitor who sees the whole area "
                "must load about {} at once, mostly to draw things too small to see.").format(
                    len(slow), len(self.loads), size_text(now)))
        else:
            self.verdict_title.setText(tr("Zoomed out, this map is fine"))
            self.verdict_text.setText(tr("A visitor who sees the whole area loads about {} at once. "
                                         "Nothing needs to change.").format(size_text(now)))
        sizes = {"as-is": now, zoom_load.BALANCED: self._answer_bytes[zoom_load.BALANCED],
                 FAST: self._answer_bytes[FAST], "custom": after}
        for key, label in self.answer_sizes.items():
            colour = RED if sizes[key] >= max(zoom_load.HEAVY_BYTES * 1.5, now * 0.9) and heavy else GREEN
            label.setText("<b style='color:{}'>{}</b><br><span style='color:{}'>{}</span>".format(
                colour, size_text(sizes[key]), GREY, tr("loaded at once")))
        changes = self.changes()
        names = {"as-is": tr("Nothing changes"), "custom": tr("What changes")}
        self.changes_title.setText(names.get(self.preset) or (
            tr("What changes with “{}”").format(speed_names()[self.preset]) if changes else tr("Nothing changes")))
        rows = ["<tr><td style='padding-right:18px'><b>{}</b></td><td>{}</td></tr>".format(
            short_name(name, 40), "; ".join(parts)) for name, parts in changes]
        same = [load.name for load in self.loads if load.name not in {name for name, _ in changes}]
        if same and changes:
            rows.append("<tr><td style='padding-right:18px'><b>{}</b></td><td style='color:{}'>{}</td></tr>".format(
                tr("{} other layer(s)").format(len(same)) if len(same) > 3 else ", ".join(short_name(n, 30) for n in same),
                GREY, tr("no change")))
        self.changes_label.setText("<table cellspacing='3'>{}</table>".format("".join(rows)) if changes
                             else "<span style='color:{}'>{}</span>".format(GREY, tr("Every layer stays as it is.")))
        text = tr("Heaviest view now: about {} (zoom level {}, all layers together).").format(size_text(now), now_zoom)
        if changes:
            text += " " + tr("As set here: about {} (zoom level {}).").format(size_text(after), after_zoom)
        self.summary.setText(text)
        self.apply_button.setEnabled(bool(changes))
        self.apply_button.setToolTip("" if changes else tr("Nothing to apply: every layer is as it is now"))

    # ------------------------------------------------------------------ result
    def chosen(self):
        """{layer id: (min scale or None, labels min scale or None)} of the
        rows whose scales differ from now (None: that limit stays; 0: no
        limit)."""
        result = {}
        for load in self.loads:
            picks = self.picks.get(load.layer_id, {})
            features = labels = None
            start = load.shown_from
            if "features" in picks and picks["features"].zoom() != load.shown_from:
                features, start = picks["features"].scale(), picks["features"].zoom()
            if "labels" in picks:
                zoom = picks["labels"].zoom()
                with_layer, was_with = zoom <= start, load.labels_from <= load.shown_from
                if with_layer and not was_with:
                    labels = 0.0  # (hidden there anyway: no labels limit of its own)
                elif not with_layer and zoom != load.labels_from:
                    labels = picks["labels"].scale()
            if features is None and labels is None:
                continue
            result[load.layer_id] = (features, labels)
        return result

    def chosen_modes(self):
        """{layer id: (mode, below zoom or None)} of the rows whose drawing
        when zoomed out differs from now."""
        result = {}
        for load in self.loads:
            pick = self.picks.get(load.layer_id, {}).get("mode")
            if pick is not None and pick.value() != (load.zoomed_out, load.zoomed_out_below):
                result[load.layer_id] = pick.value()
        return result


class SlowMapQuestion(QDialog):
    """Before an export of a map that would be slow zoomed out: make it
    fast, choose, keep everything or cancel. ``answer``: "fast" | "faster"
    (choose) | "as-is" | "cancel"; ``remind``: ask again next time."""

    def __init__(self, parent, names, now: float, after: float):
        super().__init__(parent)
        self.answer = "cancel"
        self.setWindowTitle(tr("Before the map is made"))
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(_title(tr("This map would be slow when zoomed out")))
        shown = [short_name(name, 30) for name in names[:4]]
        listed = ", ".join(shown) + (" " + tr("and {} more").format(len(names) - 4) if len(names) > 4 else "")
        text = QLabel(tr("{} have many things too small to see, or too many labels, when the whole area is "
                         "on screen. They can appear as the visitor zooms in.").format(listed)
                      if len(names) > 1 else
                      tr("{} has many things too small to see, or too many labels, when the whole area is "
                         "on screen. They can appear as the visitor zooms in.").format(listed))
        text.setWordWrap(True)
        layout.addWidget(text)
        bars = self.bars = LoadBars()
        bars.set_values(now, after)
        layout.addWidget(bars)
        row = QHBoxLayout()
        fast = QPushButton(tr("Make it fast  (recommended)"))
        fast.setDefault(True)
        fast.setMinimumHeight(32)
        fast.setToolTip(tr("Applies the suggested settings to these layers, then makes the map"))
        choose = QPushButton(tr("Let me choose…"))
        keep = QPushButton(tr("Keep everything"))
        keep.setToolTip(tr("Makes the map as it is (slow when zoomed out)"))
        cancel = QPushButton(tr("Cancel"))
        for button, answer in ((fast, "fast"), (choose, "faster"), (keep, "as-is"), (cancel, "cancel")):
            button.clicked.connect(lambda _on=False, a=answer: self._answer(a))
            row.addWidget(button)
            if button is keep:
                row.addStretch(1)
        layout.addLayout(row)
        self.again = QCheckBox(tr("Check this before every export"))
        self.again.setChecked(True)
        self.again.setToolTip(tr("Unticked: exports no longer check this (the Map tab's Speed when zoomed "
                                 "out… button still does)"))
        layout.addWidget(self.again)
        self.resize(680, self.sizeHint().height())

    def _answer(self, answer: str) -> None:
        self.answer = answer
        self.accept()

    @property
    def remind(self) -> bool:
        return self.again.isChecked()
