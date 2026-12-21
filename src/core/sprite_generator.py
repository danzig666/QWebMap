"""
sprite_generator.py

Generates MapLibre-compatible sprite sheets from QGIS marker symbols and
pre-rendered pattern images. Output: sprite.png / sprite.json and
sprite@2x.png / sprite@2x.json.

Rendering and packing are separate steps:

* ``SymbolImage`` renders one *whole QGIS symbol* (never a bare symbol layer)
  at a given scale. Rendering errors propagate as exceptions — they are never
  replaced by a transparent image — and a symbol that is transparent *by
  design* is reported as such.
* ``fidelity.assets.pack`` lays completed images out deterministically.
* The @2x sheet is rendered at twice the resolution, not upscaled from @1x.

scale_factor oversamples symbols (icons only): the image is rendered
scale_factor× larger and declares ``pixelRatio = scale_factor`` so its
logical size — what MapLibre lays out — is the symbol's real size.
"""

import math
from io import BytesIO
from dataclasses import dataclass, field
from json import dumps
from os import makedirs
from os.path import join
from typing import Dict, List, Optional, Union


from PIL import Image
from qgis.core import (Qgis, QgsEllipseSymbolLayer, QgsExpressionContext, QgsExpressionContextScope,
                       QgsExpressionContextUtils, QgsFeature, QgsFields, QgsField,
                       QgsFillSymbol, QgsMapToPixel, QgsMarkerSymbol, QgsProperty, QgsRenderContext,
                       QgsSimpleFillSymbolLayer,
                       QgsSimpleLineSymbolLayer, QgsSimpleMarkerSymbolLayer, QgsSymbol,
                       QgsSymbolLayer)
from qgis.PyQt.QtCore import qVersion

from .fidelity.assets import AtlasEntry, pack, symmetric_crop_box
from .fidelity import zoom as fidelity_zoom
from .fidelity import map_view
from .fidelity.qgis_expr import enclosed
from .fidelity.render_context import with_map_distances
from .fidelity.diagnostics import DiagnosticCollector
from .reference_scale import _NUMERIC_PROPERTIES

_QT_VERSION = int(qVersion()[0])
if _QT_VERSION == 5:
    from PyQt5.QtCore import QSize, QBuffer, QIODevice, QPointF
    from PyQt5.QtGui import QImage, QPainter
    _IO_READ_WRITE = QIODevice.ReadWrite
    _ARGB = QImage.Format_ARGB32_Premultiplied
    _ANTIALIAS = QPainter.Antialiasing
else:
    from PyQt6.QtCore import QSize, QBuffer, QIODevice, QIODeviceBase as QIODevice, QPointF
    from PyQt6.QtGui import QImage, QPainter
    _IO_READ_WRITE = QIODevice.OpenModeFlag.ReadWrite
    _ARGB = QImage.Format.Format_ARGB32_Premultiplied
    _ANTIALIAS = QPainter.RenderHint.Antialiasing

Img = Image.Image  # (typing.TypeAlias needs Python 3.10)

# Side of a fill / line symbol preview (fallback pattern texture), CSS px.
_PREVIEW_CSS_PX = 128
_MAX_CANVAS_PX = 4096
# First canvas when QGIS's bounds of a marker are larger than the largest.
_PROBE_CANVAS_PX = 1024
# WebGL MAX_TEXTURE_SIZE on common desktop GPUs; many phones allow 4096.
MAX_SHEET_PX = 16384
# Larger sheets fail on many phones and integrated GPUs: a warning.
LARGE_SHEET_PX = 8192
_PX_PER_MM = 96.0 / 25.4


class SpriteInputError(TypeError):
    """A renderer received something other than a whole ``QgsSymbol``."""


class SpriteRenderError(RuntimeError):
    """QGIS failed to render a symbol."""


@dataclass
class SpriteRequest:
    """A symbol to render into the sprite sheet.

    ``bake_rotation``: keep the symbol's own angle in the image. Point
    markers set it to False because the style applies ``icon-rotate``;
    rotating in both places would double the rotation.
    """

    symbol: QgsSymbol
    bake_rotation: bool = True
    # Map units per logical sprite pixel for symbols sized in map units; the
    # style scales the icon with zoom (see maplibre_converter).
    map_units_per_pixel: float = 1.0
    # Attribute values used to evaluate data-defined properties (variants).
    attributes: Optional[Dict[str, object]] = None
    # Oversampling (= declared pixelRatio of the 1x image); None: generator default.
    oversampling: Optional[float] = None
    # An animated marker's frame: drawn with the render context at this frame
    # of an animation running at ``frame_rate`` frames a second (QGIS picks
    # the image's frame from them); None: not animated.
    frame: Optional[int] = None
    frame_rate: float = 0.0
    # Only the symbol's buffer (QGIS 3.40+ symbol buffer settings): the
    # image under the symbol's split layers (RulesFlattener._buffer_rule).
    buffer_only: bool = False
    # A line or fill symbol drawn along these points (CSS px around the
    # image's centre, y down; a fill: a ring), e.g. a label's callout
    # (fidelity.callouts); None: a marker at the centre.
    path: Optional[tuple] = None


@dataclass
class PatternImages:
    """Pre-rendered periodic pattern cell at 1x and 2x (no cropping)."""

    img_1x: Img
    img_2x: Img
    # Stretch metadata (logical px), e.g. for label background frames.
    metadata: Optional[Dict[str, object]] = None
    # Image px per logical px of the 1x image (its declared pixelRatio; the
    # 2x image: twice it). A frame scaled up by icon-size keeps sharp edges.
    density: float = 1.0
    # The 2x image in the 1x sheet too (declared at twice the density): a
    # map-unit texture MapLibre stretches up to 2x until the next zoom stays
    # sharp instead of blurring its 1x pixels.
    retina_1x: bool = False


def _path_reach(points) -> float:
    """CSS px from the image centre to the edge of a symbol drawn along
    ``points`` (SymbolImage.path), with room for its stroke and effects."""
    return max((max(abs(x), abs(y)) for x, y in points), default=0.0) + 32


def _path_canvas(points, scale_factor: float) -> int:
    """Canvas side (px) of a symbol drawn along ``points``."""
    return int(2 * _path_reach(points) * scale_factor) + 2


def _pixels_to_millimeters(symbol: QgsSymbol) -> None:
    """Sizes in pixels as the same millimetres (96 DPI): QGIS draws pixel
    sizes 1:1 whatever the render context's scale, so an oversampled sprite
    (e.g. the @2x sheet) of a pixel-sized marker came out at its 1x size.
    Sub-symbols (a filled marker's fill) and the symbol's buffer too."""
    buffer = symbol.bufferSettings() if hasattr(symbol, "bufferSettings") else None
    for layer in symbol.symbolLayers() + ([buffer] if buffer is not None else []):
        _object_pixels_to_millimeters(layer)
        sub = layer.subSymbol() if layer is not buffer else layer.fillSymbol()
        if sub is not None:
            _pixels_to_millimeters(sub)


def _scale_data_defined(layer, props, unit_getter: str, factor: float) -> None:
    """The data-defined values in the unit ``unit_getter`` names times
    ``factor`` (their unit changed: a 5 px stroke was drawn 5 mm wide)."""
    for name in _NUMERIC_PROPERTIES.get(unit_getter, ()):
        key = getattr(QgsSymbolLayer.Property, name, None)
        if key is not None and props.isActive(key):
            props.setProperty(key, QgsProperty.fromExpression(
                f"{enclosed(props.property(key).asExpression())} * {factor!r}"))
    key = QgsSymbolLayer.Property.PropertyOffset
    if unit_getter == "offsetUnit" and props.isActive(key):
        text = enclosed(props.property(key).asExpression())
        if isinstance(layer.offset(), QPointF):  # "x,y" or [x, y]
            point = "if(try(array_length(@q2vt_o)) IS NOT NULL, @q2vt_o, string_to_array(to_string(@q2vt_o), ','))"
            text = (f"with_variable('q2vt_o', {text}, if(@q2vt_o IS NULL, NULL, "
                    f"array_foreach({point}, to_real(@element) * {factor!r})))")
        else:
            text = f"{text} * {factor!r}"
        props.setProperty(key, QgsProperty.fromExpression(text))


def _object_pixels_to_millimeters(layer) -> None:
    """``_pixels_to_millimeters`` of one symbol layer (or buffer settings)."""
    pixels = Qgis.RenderUnit.Pixels
    props = layer.dataDefinedProperties() if hasattr(layer, "dataDefinedProperties") else None
    for unit_getter in [name for name in dir(layer)
                        if name.endswith("Unit") and not name.startswith("set")]:
        base = unit_getter[:-len("Unit")]
        setter = f"set{base[:1].upper()}{base[1:]}"
        unit_setter = f"set{unit_getter[:1].upper()}{unit_getter[1:]}"
        if not all(hasattr(layer, name) for name in (base, setter, unit_setter)):
            continue
        # A random fill's densityArea is an area: px² to mm².
        per_mm = _PX_PER_MM ** 2 if base == "densityArea" else _PX_PER_MM
        try:
            if getattr(layer, unit_getter)() != pixels:
                continue
            value = getattr(layer, base)()
            if isinstance(value, QPointF):
                value = QPointF(value.x() / per_mm, value.y() / per_mm)
            elif isinstance(value, (int, float)):
                value = value / per_mm
            else:
                continue
            getattr(layer, setter)(value)
            getattr(layer, unit_setter)(Qgis.RenderUnit.Millimeters)
            if props is not None:
                _scale_data_defined(layer, props, unit_getter, 1.0 / per_mm)
        except (TypeError, AttributeError, RuntimeError):
            continue


# Symbol layers whose zero stroke width QGIS draws with a cosmetic pen (one
# device pixel). A font marker's zero stroke is no stroke and an SVG's goes
# into the SVG: those are left alone.
_HAIRLINE_WIDTHS = ((QgsSimpleMarkerSymbolLayer, "strokeWidth"), (QgsEllipseSymbolLayer, "strokeWidth"),
                    (QgsSimpleFillSymbolLayer, "strokeWidth"), (QgsSimpleLineSymbolLayer, "width"))


def _hairlines_to_one_pixel(symbol: QgsSymbol) -> None:
    """Zero stroke widths as one CSS pixel (1/96 in), sub-symbols included:
    QGIS draws them one device pixel wide whatever the render context's
    scale, so a sprite oversampled 3x showed them a third of a pixel wide
    (the black outline of a flow arrow faded to grey). Lines: hairline() in
    maplibre_converter."""
    for layer in symbol.symbolLayers():
        getter = next((name for cls, name in _HAIRLINE_WIDTHS if isinstance(layer, cls)), None)
        props = layer.dataDefinedProperties()
        if getter and getattr(layer, getter)() == 0 and not (
                props is not None and props.isActive(QgsSymbolLayer.Property.PropertyStrokeWidth)):
            setter = f"set{getter[:1].upper()}{getter[1:]}"
            getattr(layer, setter)(1.0 / _PX_PER_MM)
            getattr(layer, f"{setter}Unit")(Qgis.RenderUnit.Millimeters)
        sub = layer.subSymbol()
        if sub is not None:
            _hairlines_to_one_pixel(sub)


@dataclass
class SymbolImage:
    """Render a QGIS symbol as a centre-preserving cropped PIL image."""

    symbol: QgsSymbol
    name: str
    scale_factor: float = 1
    bake_rotation: bool = True
    map_units_per_pixel: float = 1.0
    attributes: Optional[Dict[str, object]] = None
    # Map scale of the render context (QgsMapUnitScale scale ranges read
    # it); None: the scale of map_units_per_pixel per CSS pixel.
    renderer_scale: Optional[float] = None
    # Animation frame and rate of the render context (SpriteRequest.frame).
    frame: Optional[int] = None
    frame_rate: float = 0.0
    # Only the symbol's buffer (SpriteRequest.buffer_only).
    buffer_only: bool = False
    # The points a line / fill symbol is drawn along (SpriteRequest.path).
    path: Optional[tuple] = None
    img: Img = field(init=False)
    width: int = field(init=False)
    height: int = field(init=False)
    transparent: bool = field(init=False, default=False)
    # Canvas QGIS's bounds asked for when it was over _MAX_CANVAS_PX.
    _bounds_claimed: int = field(init=False, default=0)

    def __post_init__(self):
        if not isinstance(self.symbol, QgsSymbol):
            raise SpriteInputError(
                f"Sprite '{self.name}' expects a QgsSymbol, got {type(self.symbol).__name__}; "
                "wrap symbol layers in a matching symbol first."
            )
        self._render()

    def _marker_canvas(self, symbol: QgsMarkerSymbol, context_factory, feature=None,
                       expression_context=None) -> int:
        """Canvas size (px) that holds the marker drawn at the image centre
        (with the variant's attributes: e.g. a data-defined character)."""
        probe = QImage(1, 1, _ARGB)
        painter = QPainter(probe)
        try:
            context = context_factory(painter)
            if expression_context is not None:
                context.setExpressionContext(QgsExpressionContext(expression_context))
            symbol.startRender(context, feature.fields() if feature else QgsFields())
            bounds = symbol.bounds(QPointF(0, 0), context, feature or QgsFeature())
            symbol.stopRender(context)
        finally:
            painter.end()
        extent = max(abs(bounds.left()), abs(bounds.right()), abs(bounds.top()),
                     abs(bounds.bottom()), 1.0)
        canvas = int(math.ceil(2 * extent)) + 16
        if canvas > _MAX_CANVAS_PX:
            # QGIS's bounds of a rotated, anchored SVG marker (or of one with
            # a random data-defined angle, evaluated again for the drawing)
            # can lie hundreds of pixels from its ink: draw it and believe
            # the ink, which _render_marker grows the canvas for. Too large
            # only when the ink still reaches the edge of the largest canvas.
            self._bounds_claimed = canvas
            return _PROBE_CANVAS_PX
        return canvas

    def _context(self, painter):
        context = with_map_distances(QgsRenderContext.fromQPainter(painter))
        context.setScaleFactor(_PX_PER_MM * self.scale_factor)
        context.setMapToPixel(QgsMapToPixel(self.map_units_per_pixel / self.scale_factor))
        # Left at 1, a scale range of a map-unit size (QgsMapUnitScale::
        # computeMapUnitsPerPixel) shrank the marker thousands of times.
        context.setRendererScale(self.renderer_scale
                                 or fidelity_zoom.scale_of_map_units_per_px(self.map_units_per_pixel))
        context.setFlag(Qgis.RenderContextFlag.Antialiasing, True)
        if self.frame is not None and self.frame_rate > 0:
            # Without them QGIS picks an animated marker's frame by the clock.
            context.setFrameRate(self.frame_rate)
            context.setCurrentFrame(self.frame)
        return context

    def _render_marker(self, symbol: QgsMarkerSymbol, canvas: int = 0) -> QImage:
        """Draw a marker at the image centre with an explicit render context.

        Physical units use ``scale_factor`` × 96 DPI; map units use
        ``map_units_per_pixel`` / ``scale_factor``. (``asImage`` previews
        render map units at an arbitrary fixed scale.) The canvas is sized
        from the symbol's rendered bounds.
        """
        feature, expression_context = self._feature_context()
        canvas = self._marker_canvas(symbol, self._context, feature, expression_context)
        while True:
            image = self._draw_marker(symbol, canvas, feature, expression_context)
            # The bounds leave out some ink (the outline of a filled marker's
            # fill: a thick map-unit ring was cut off zoomed in): ink at the
            # edge of the canvas, draw again on a larger one.
            bbox = self._qt_to_pil(image).getbbox()
            inside = bbox is not None and (
                bbox[0] > 0 and bbox[1] > 0 and bbox[2] < canvas and bbox[3] < canvas)
            if canvas >= _MAX_CANVAS_PX and not inside and self._bounds_claimed:
                raise SpriteRenderError(
                    f"Sprite '{self.name}' would be {self._bounds_claimed} px wide; reduce its "
                    "size or the export's zoom range")
            if bbox is None or canvas >= _MAX_CANVAS_PX or inside:
                return image
            canvas = min(_MAX_CANVAS_PX, canvas * 2)

    def _feature_context(self):
        """(feature, expression context) of the variant's attributes."""
        expression_context = QgsExpressionContext([QgsExpressionContextUtils.globalScope(),
                                                   map_view.scope()])
        feature = None
        if self.attributes:
            fields = QgsFields()
            for name in self.attributes:
                fields.append(QgsField(name))
            feature = QgsFeature(fields)
            for name, value in self.attributes.items():
                feature.setAttribute(name, value)
            scope = QgsExpressionContextScope()
            scope.setFeature(feature)
            scope.setFields(fields)
            expression_context.appendScope(scope)
        return feature, expression_context

    def _draw_marker(self, symbol, canvas: int, feature, expression_context) -> QImage:
        image = QImage(canvas, canvas, _ARGB)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(_ANTIALIAS)
        context = self._context(painter)
        context.setExpressionContext(QgsExpressionContext(expression_context))
        try:
            symbol.startRender(context, feature.fields() if feature else QgsFields())
            symbol.renderPoint(QPointF(canvas / 2.0, canvas / 2.0), feature, context)
            symbol.stopRender(context)
        finally:
            painter.end()
        return image

    def _render_path(self, symbol, points) -> QImage:
        """A line symbol along ``points`` (a fill symbol: in the ring), CSS
        px around the image's centre, y down, as QGIS draws it there (its
        own pen, dashes, effects)."""
        from qgis.PyQt.QtGui import QPolygonF  # pylint: disable=import-outside-toplevel
        # Room for the stroke and its effects around the path.
        canvas = _path_canvas(points, self.scale_factor)
        if canvas > _MAX_CANVAS_PX:
            # Cut to the cap, the 2x image of a long callout was shorter
            # than the 1x one (SpriteGenerator lowers the density instead).
            raise SpriteRenderError(f"Sprite '{self.name}' would be {canvas} px wide")
        image = QImage(canvas, canvas, _ARGB)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(_ANTIALIAS)
        context = self._context(painter)
        feature, expression_context = self._feature_context()
        context.setExpressionContext(QgsExpressionContext(expression_context))
        polygon = QPolygonF([QPointF(canvas / 2.0 + x * self.scale_factor, canvas / 2.0 + y * self.scale_factor)
                             for x, y in points])
        try:
            symbol.startRender(context, QgsFields())
            if isinstance(symbol, QgsFillSymbol):
                symbol.renderPolygon(polygon, None, feature, context)
            else:
                symbol.renderPolyline(polygon, feature, context)
            symbol.stopRender(context)
        finally:
            painter.end()
        return image

    def _render_preview(self, symbol) -> QImage:
        """A fill / line symbol's preview (a pattern approximation) on a
        _PREVIEW_CSS_PX square, drawn with the sprite's render context so
        the 1x and 2x images show the same pattern. (On a fixed 1000 /
        2000 px canvas each preview was a 333 CSS px texture: a dozen made
        an 8000 px @2x sheet that phones cannot load.)"""
        side = max(1, int(round(_PREVIEW_CSS_PX * self.scale_factor)))
        image = QImage(side, side, _ARGB)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(_ANTIALIAS)
        context = self._context(painter)
        context.setExpressionContext(QgsExpressionContext(self._feature_context()[1]))
        try:
            symbol.drawPreviewIcon(painter, QSize(side, side), context)
        finally:
            painter.end()
        return image

    def _render_buffer(self, symbol: QgsMarkerSymbol) -> QImage:
        """Only the buffer QGIS draws under ``symbol`` (its symbol buffer
        settings): the symbol drawn with its buffer and without it, on one
        canvas; the buffer is what lies under the symbol (premultiplied:
        with = symbol + buffer × (1 - symbol alpha)). Under opaque parts of
        the symbol (hidden there by its layers) the buffer's own colour."""
        import numpy as np  # pylint: disable=import-outside-toplevel
        with_buffer = self._render_marker(symbol)
        plain = symbol.clone()
        plain.bufferSettings().setEnabled(False)
        feature, expression_context = self._feature_context()
        without = self._draw_marker(plain, with_buffer.width(), feature, expression_context)

        def pixels(image):
            ptr = image.constBits()
            ptr.setsize(image.sizeInBytes() if hasattr(image, "sizeInBytes") else image.byteCount())
            rows = np.frombuffer(ptr, dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
            return rows[:, :image.width() * 4].reshape(image.height(), image.width(), 4).astype(np.float64)

        both, top = pixels(with_buffer), pixels(without)
        cover = top[..., 3:4] / 255.0  # B G R A premultiplied (little endian ARGB32)
        open_ = np.clip(1.0 - cover, 1e-6, 1.0)
        under = np.clip((both - top) / open_, 0, 255)
        color = symbol.bufferSettings().fillSymbol().color()
        alpha = color.alphaF() * symbol.bufferSettings().fillSymbol().opacity()
        fill = np.array([color.blue(), color.green(), color.red(), 255.0]) * alpha
        under = np.where(cover >= 0.995, fill, under)
        out = np.ascontiguousarray(np.rint(under).astype(np.uint8))
        image = QImage(out.tobytes(), out.shape[1], out.shape[0], out.shape[1] * 4, _ARGB)
        return image.copy()

    @staticmethod
    def _independent_copy(symbol: QgsSymbol) -> QgsSymbol:
        """A copy sharing no data-defined property state with ``symbol``.

        ``clone()`` shares each QgsProperty's cached expression; a sprite
        variant rendered from such a clone intermittently evaluated its
        data-defined character to NULL. A symbol read back from XML has
        fresh properties."""
        from qgis.core import QgsReadWriteContext, QgsSymbolLayerUtils  # pylint: disable=import-outside-toplevel
        from qgis.PyQt.QtXml import QDomDocument  # pylint: disable=import-outside-toplevel
        clone = symbol.clone()
        document = QDomDocument()
        element = QgsSymbolLayerUtils.saveSymbol("sprite", clone, document, QgsReadWriteContext())
        copy = QgsSymbolLayerUtils.loadSymbol(element, QgsReadWriteContext())
        return copy if copy is not None else clone

    def _render(self):
        """Render at the requested scale and crop symmetrically about the origin."""
        symbol = self._independent_copy(self.symbol)
        if not self.bake_rotation and isinstance(symbol, QgsMarkerSymbol):
            symbol.setAngle(0)
        if self.scale_factor > 1 and isinstance(symbol, QgsMarkerSymbol):
            _hairlines_to_one_pixel(symbol)
        if self.scale_factor != 1:
            _pixels_to_millimeters(symbol)
        if self.path is not None:
            qt_img = self._render_path(symbol, self.path)
        elif isinstance(symbol, QgsMarkerSymbol) and self.buffer_only:
            qt_img = self._render_buffer(symbol)
        elif isinstance(symbol, QgsMarkerSymbol):
            qt_img = self._render_marker(symbol)
        else:
            qt_img = self._render_preview(symbol)
        if qt_img is None or qt_img.isNull():
            raise SpriteRenderError(f"QGIS returned an empty image for sprite '{self.name}'")
        pil_img = self._qt_to_pil(qt_img)
        bbox = pil_img.getbbox()
        if bbox is None:
            # Transparent by design (e.g. fully transparent colors): keep a
            # valid 1x1 image and flag it, distinct from a failed render.
            self.transparent = True
            self.img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        else:
            self.img = pil_img.crop(symmetric_crop_box(bbox, pil_img.width, pil_img.height))
        self.img.name = self.name
        self.width = self.img.width
        self.height = self.img.height

    @staticmethod
    def _qt_to_pil(qt_img: QImage) -> Img:
        """Convert a QImage to an RGBA PIL image (errors propagate)."""
        buffer = QBuffer()
        buffer.open(_IO_READ_WRITE)
        if not qt_img.save(buffer, "PNG"):
            raise SpriteRenderError("Could not encode rendered symbol as PNG")
        bio = BytesIO(bytes(buffer.data()))
        buffer.close()
        bio.seek(0)
        img = Image.open(bio)
        img.load()
        return img.convert("RGBA")


class SpriteGenerator:
    """Orchestrate the sprite pipeline: render → pack → JSON → save."""

    def __init__(
        self,
        symbols_dict: Dict[str, Union[QgsSymbol, SpriteRequest]],
        output_dir: str,
        scale_factor: int = 1,
        test_mode: bool = False,
        diagnostics: Optional[DiagnosticCollector] = None,
        pattern_images: Optional[Dict[str, PatternImages]] = None,
    ):
        self.symbols_dict = symbols_dict
        self.pattern_images = pattern_images or {}
        self.output_dir = output_dir
        self.scale_factor = scale_factor
        self.lower_factor = 2
        self.test_mode = test_mode
        self.diagnostics = diagnostics or DiagnosticCollector()
        self.failed: Dict[str, str] = {}
        self.names: List[str] = []
        self.index: Dict[int, Dict[str, dict]] = {}

    def _render_entry(self, name: str, request) -> Optional[AtlasEntry]:
        if not isinstance(request, SpriteRequest):
            request = SpriteRequest(request)
        try:
            quality = request.oversampling or self.scale_factor
            if request.path is not None and \
                    _path_canvas(request.path, quality * self.lower_factor) > _MAX_CANVAS_PX:
                # A long callout: a lower density (declared as its pixelRatio)
                # keeps its 2x image within the largest canvas, whole.
                quality = (_MAX_CANVAS_PX - 2) / (2.0 * _path_reach(request.path) * self.lower_factor)
            frame = {"frame": request.frame, "frame_rate": request.frame_rate}
            frame["buffer_only"] = request.buffer_only
            frame["path"] = request.path
            one = SymbolImage(request.symbol, name, quality, request.bake_rotation,
                              request.map_units_per_pixel, request.attributes, **frame)
            two = SymbolImage(request.symbol, name, quality * self.lower_factor,
                              request.bake_rotation, request.map_units_per_pixel,
                              request.attributes, **frame)
        except SpriteInputError as err:
            self.failed[name] = str(err)
            self.diagnostics.add("Q2VT_SPRITE_WRONG_INPUT", str(err), component=name)
            return None
        except Exception as err:  # noqa: BLE001 - any QGIS/PIL failure is reported
            self.failed[name] = str(err)
            self.diagnostics.add("Q2VT_SPRITE_RENDER_FAILED",
                                 f"Sprite '{name}' could not be rendered: {err}",
                                 component=name, detail=repr(err))
            return None
        if one.transparent:
            self.diagnostics.add("Q2VT_SPRITE_TRANSPARENT",
                                 f"Sprite '{name}' is fully transparent", component=name)
        # Oversampled images declare their oversampling as pixelRatio so the
        # logical icon size equals the symbol size (icon-size 1).
        return AtlasEntry(name, {
            1: (one.img, round(quality, 4)),
            self.lower_factor: (two.img, round(quality * self.lower_factor, 4)),
        })

    def generate(self) -> Optional[str]:
        """Run the sprite pipeline; return the output directory or None if nothing was written."""
        entries: List[AtlasEntry] = []
        for name, request in self.symbols_dict.items():
            entry = self._render_entry(name, request)
            if entry:
                entries.append(entry)
        for name, images in self.pattern_images.items():
            density = images.density
            if images.retina_1x:
                entries.append(AtlasEntry(name, {
                    1: (images.img_2x, self.lower_factor * density),
                    self.lower_factor: (images.img_2x, self.lower_factor * density)},
                    dict(images.metadata or {})))
                continue
            entries.append(AtlasEntry(name, {1: (images.img_1x, density),
                                             self.lower_factor: (images.img_2x, self.lower_factor * density)},
                                      dict(images.metadata or {})))
        if not entries:
            return None
        atlas = pack(entries, ratios=(1, self.lower_factor))
        for ratio, sheet in atlas.sheets.items():
            if max(sheet.size) > MAX_SHEET_PX:
                self.diagnostics.add(
                    "Q2VT_SPRITE_SHEET_TOO_LARGE",
                    f"Sprite sheet @{ratio}x is {sheet.width}x{sheet.height} px; browsers whose "
                    f"GPU textures are smaller than {max(sheet.size)} px draw no icons or "
                    "patterns.", component="sprite")
            elif max(sheet.size) > LARGE_SHEET_PX:
                self.diagnostics.add(
                    "Q2VT_SPRITE_SHEET_LARGE",
                    f"Sprite sheet @{ratio}x is {sheet.width}x{sheet.height} px; phones and GPUs "
                    f"whose textures are smaller than {max(sheet.size)} px draw no icons or "
                    "patterns.", component="sprite")
        self.index = atlas.index
        self.names = sorted(atlas.index[1])

        sprite_dir = join(self.output_dir, "sprite")
        makedirs(sprite_dir, exist_ok=True)
        atlas.sheets[1].save(join(sprite_dir, "sprite.png"))
        atlas.sheets[self.lower_factor].save(join(sprite_dir, f"sprite@{self.lower_factor}x.png"))
        with open(join(sprite_dir, "sprite.json"), "w", encoding="utf8") as f:
            f.write(dumps(atlas.index[1], indent=2))
        with open(join(sprite_dir, f"sprite@{self.lower_factor}x.json"), "w", encoding="utf8") as f:
            f.write(dumps(atlas.index[self.lower_factor], indent=2))

        if self.test_mode:
            self._verify_coordinates(atlas)
        return self.output_dir

    def _verify_coordinates(self, atlas):
        """Extract and save individual crops to verify sprite coordinates."""
        for ratio, sprite in atlas.sheets.items():
            test_dir = join(self.output_dir, f"test_{ratio}x")
            makedirs(test_dir, exist_ok=True)
            for name, c in atlas.index[ratio].items():
                x, y, w, h = c["x"], c["y"], c["width"], c["height"]
                crop = sprite.crop((x, y, x + w, y + h))
                safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)
                crop.save(join(test_dir, f"{safe_name}.png"))


if __name__ == "__console__":
    pass


def render_ring(symbol, ring, width: int, height: int, pixel_ratio: float):
    """A fill symbol drawn in ``ring`` (logical px, y down) on a ``width``
    x ``height`` logical px image at ``pixel_ratio`` (a PIL image; None
    when QGIS drew nothing): a balloon callout's stretchable icon."""
    from qgis.PyQt.QtGui import QPolygonF  # pylint: disable=import-outside-toplevel
    image = QImage(max(1, round(width * pixel_ratio)), max(1, round(height * pixel_ratio)), _ARGB)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(_ANTIALIAS)
    context = with_map_distances(QgsRenderContext.fromQPainter(painter))
    context.setScaleFactor(_PX_PER_MM * pixel_ratio)
    context.setFlag(Qgis.RenderContextFlag.Antialiasing, True)
    context.setExpressionContext(QgsExpressionContext([QgsExpressionContextUtils.globalScope()]))
    symbol = symbol.clone()
    try:
        symbol.startRender(context, QgsFields())
        symbol.renderPolygon(QPolygonF([QPointF(x * pixel_ratio, y * pixel_ratio) for x, y in ring]),
                             None, None, context)
        symbol.stopRender(context)
    finally:
        painter.end()
    out = SymbolImage._qt_to_pil(image)  # pylint: disable=protected-access
    return out if out.getbbox() is not None else None
