"""
badge_images.py

Badges of HTML labels as images: a run of label text on a background
colour ("background-color" in the label's HTML), which QGIS draws as a box
behind that run. MapLibre has no background per part of a text, so QGIS
draws each badge - its text in its font, colour and size, on its box, with
the label's buffer - into an image the label shows inline (fidelity
html_labels: the badge's section is that image).

Drawn at the label's size in CSS px (MapLibre draws images in a text at
their own size, unscaled by text-size or font-scale: a label whose size
changes with the zoom gets the badges of one size). The image is the box
(and the buffer around its text where it reaches out); MapLibre centres it
on the line (vertical-align).
"""

import html
from typing import Optional, Tuple

from PIL import Image
from qgis.core import Qgis, QgsRenderContext, QgsTextFormat, QgsTextRenderer
from qgis.PyQt.QtCore import QPointF
from qgis.PyQt.QtGui import QColor, QImage, QPainter

from .fidelity.html_labels import Run, font_key_parts

PX_PER_MM = 96.0 / 25.4


def _pixels(value: float, unit) -> Optional[float]:
    """A size in CSS px at 96 dpi; None for map units (no fixed size)."""
    name = str(getattr(unit, "name", unit)).lower()
    if "millimeter" in name:
        return value * PX_PER_MM
    if "point" in name:
        return value * 96.0 / 72.0
    if "pixel" in name:
        return value
    if "inch" in name:
        return value * 96.0
    return None


def badge_format(text_format: QgsTextFormat, size_px: Optional[float] = None
                 ) -> Optional[Tuple[QgsTextFormat, float]]:
    """(the label's format for its badges: HTML on, no label background or
    shadow (MapLibre draws those around the whole label), sizes in px for a
    ``size_px`` font (default: the label's size); that size). None where
    the label has no fixed size on screen (map units) and none is given."""
    label_px = _pixels(text_format.size(), text_format.sizeUnit())
    size_px = size_px or label_px
    if not size_px:
        return None
    ratio = size_px / label_px if label_px else 1.0
    out = QgsTextFormat(text_format)
    out.setAllowHtmlFormatting(True)
    out.setSize(size_px)
    out.setSizeUnit(Qgis.RenderUnit.Pixels)
    background = out.background()
    background.setEnabled(False)
    out.setBackground(background)
    shadow = out.shadow()
    shadow.setEnabled(False)
    out.setShadow(shadow)
    buffer = out.buffer()
    if buffer.enabled():
        width = _pixels(buffer.size(), buffer.sizeUnit())
        if width is None:
            buffer.setEnabled(False)
        else:
            buffer.setSize(width * ratio if label_px else width)
            buffer.setSizeUnit(Qgis.RenderUnit.Pixels)
        out.setBuffer(buffer)
    return out, size_px


def badge_html(run: Run, size_px: float) -> str:
    """The run as QGIS reads it: its text in a span of its formatting."""
    family, bold, italic = font_key_parts(run.font)
    style = [f"background-color:{run.background}"]
    if run.color:
        style.append(f"color:{run.color}")
    if family:
        style.append(f"font-family:'{family}'")
    if bold is not None:
        style.append(f"font-weight:{'bold' if bold else 'normal'}")
    if italic is not None:
        style.append(f"font-style:{'italic' if italic else 'normal'}")
    if run.scale and abs(run.scale - 1.0) > 1e-6:
        style.append(f"font-size:{size_px * run.scale:.3f}px")
    text = html.escape(run.text).replace(" ", "&nbsp;").replace("\n", "<br>")
    return f'<span style="{";".join(style)}">{text}</span>'


def render_badge(text_format: QgsTextFormat, run: Run, density: float = 1.0,
                 size_px: Optional[float] = None) -> Optional[Image.Image]:
    """The badge drawn by QGIS at ``density`` image px per CSS px (RGBA)
    for a ``size_px`` font (default: the label's), cropped to what is
    drawn; None if not drawable."""
    from qgis.core import QgsTextCharacterFormat  # pylint: disable=import-outside-toplevel
    if not hasattr(QgsTextCharacterFormat, "hasBackground"):
        return None  # (QGIS before 3.44 draws no background colours)
    made = badge_format(text_format, size_px)
    if made is None:
        return None
    fmt, size = made
    lines = [badge_html(run, size)]
    width = int(size * 4 + size * max(1.0, run.scale) * 1.2 * max(1, len(run.text)))
    height = int(size * max(1.0, run.scale) * 4)
    image = QImage(int(width * density), int(height * density), QImage.Format.Format_ARGB32)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.scale(density, density)
        context = QgsRenderContext.fromQPainter(painter)
        context.setScaleFactor(PX_PER_MM)
        context.setFlag(Qgis.RenderContextFlag.Antialiasing, True)
        baseline = height / 2.0
        QgsTextRenderer.drawText(QPointF(size, baseline), 0, Qgis.TextHorizontalAlignment.Left,
                                 lines, context, fmt)
    finally:
        painter.end()
    pil = Image.frombuffer("RGBA", (image.width(), image.height()),
                           image.constBits().asstring(image.width() * image.height() * 4),
                           "raw", "BGRA", 0, 1).copy()
    box = pil.getchannel("A").getbbox()
    if box is None:
        return None
    # The box QGIS draws spans the run's ascent and descent: the image is
    # the box (with the buffer where it reaches out), and MapLibre centres it
    # on the line (vertical-align: center in html_labels.format_expression).
    return pil.crop(box)
