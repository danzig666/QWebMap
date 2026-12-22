"""
html_labels.py

QGIS labels with "Allow HTML formatting" as MapLibre ``format`` sections.

QGIS renders a subset of HTML in label text (``QgsTextDocument``). MapLibre
has no markup, but its ``format`` expression draws consecutive text sections
each with its own scale, colour and font. The exporter splits each label into
runs of equal formatting and stores them as fields (text, font scale, colour,
font), and the style lists them:

    ["format", ["get", "q2vt_label_h0"], {"font-scale": ..., "text-color": ...,
                                          "text-font": ...}, ...]

Handled, as QGIS draws them:

* sizes: ``<sub>``/``<sup>`` (2/3 size), ``<small>`` / ``<big>`` (Qt's next
  size), ``font-size`` in pt (absolute: relative to the label's size; px
  sizes QGIS ignores);
  a closing tag ends the innermost size change, as Qt does for mismatched
  tags (``<sub>..</small>``);
* colours: ``color`` in a style, ``<font color>`` (CSS colour names, #rgb,
  #rrggbb, Qt's #aarrggbb, rgb()/rgba());
* fonts: ``<b>``/``<strong>``, ``<i>``/``<em>``, ``font-weight``,
  ``font-style``, ``font-family`` / ``<font face>`` (the first family);
* ``<br>`` and the end of a ``<p>``/``<div>`` as line breaks (QGIS 3.44+
  breaks at the end of the run after a ``<br>``: so does the export), character
  entities.

Runs with a background colour (``background-color``, ``bgcolor``: QGIS
draws a box behind that run) are "badges": MapLibre has no background per
section, so the run is drawn by QGIS into an image (its text on its box,
maplibre_converter) and the section is that image. Its slot holds the
badge's name (``badge_name``: the run, which the image is drawn from).

Not drawn: underline and strike-out; other tags keep their text.

The parser is our own (not ``QgsTextDocument``): QGIS 3.34 and 4 report
``<small>``, ``<big>``, line breaks and backgrounds differently, and the
runs must be the same in a worker process and in tests without QGIS.
"""

import functools
import html
import re
from typing import Dict, List, NamedTuple, Optional, Tuple

from . import expressions as ex

# Most runs a label keeps (beyond: the rest takes the last run's format). A
# dataset's labels get as many slots as its longest one uses (counted at
# export: q2vt_html_count), so a long label of badges costs the others
# nothing.
MAX_SECTIONS = 256
TEXT_FIELD = "q2vt_label_h{}"
BADGE_FIELD = "q2vt_label_b{}"
BADGE_PREFIX = "q2vtb|"
SCALE_FIELD = "q2vt_label_s{}"
COLOR_FIELD = "q2vt_label_c{}"
FONT_FIELD = "q2vt_label_f{}"
# Per label: 1 = a run has a background colour (a badge), 2 = more runs
# than MAX_SECTIONS (the last section keeps the rest of the text).
FLAGS_FIELD = "q2vt_label_hf"
FLAG_BACKGROUND, FLAG_TRUNCATED = 1, 2

# QgsTextRenderer::SUPERSCRIPT_SUBSCRIPT_FONT_SIZE_SCALING_FACTOR
SUB_SUP_SCALE = 2.0 / 3.0
# Qt HTML sizes: <small> one step below the default (10 pt vs 12 pt).
SMALL_SCALE = 10.0 / 12.0
BIG_SCALE = 14.0 / 12.0
_SCALES = {"sub": SUB_SUP_SCALE, "sup": SUB_SUP_SCALE, "small": SMALL_SCALE, "big": BIG_SCALE}
_TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z0-9]+)([^>]*?)(/?)\s*>")
_ATTR = re.compile(r"""([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
_VOID = {"br", "img", "hr", "meta", "input", "wbr"}


class Run(NamedTuple):
    """A piece of label text of one formatting. ``font``: "family|b|i" of
    what differs from the label's font ("" each part not changed: family,
    bold "1"/"0", italic "1"/"0"), "" when nothing does."""
    text: str
    scale: float = 1.0
    color: str = ""
    font: str = ""
    background: str = ""  # its box's colour (CSS): a badge


def _style(declarations: str) -> Dict[str, str]:
    out = {}
    for part in declarations.split(";"):
        if ":" in part:
            name, value = part.split(":", 1)
            out[name.strip().lower()] = value.strip()
    return out


def css_color(value: str) -> str:
    """A colour as MapLibre reads it (CSS); Qt's #AARRGGBB as rgba()."""
    value = (value or "").strip().strip("'\"").lower()
    if re.fullmatch(r"#[0-9a-f]{8}", value):
        alpha, red, green, blue = (int(value[i:i + 2], 16) for i in (1, 3, 5, 7))
        return f"rgba({red}, {green}, {blue}, {round(alpha / 255, 3)})"
    return value


def _frame(name: str, attributes: str) -> dict:
    """What an opening tag sets."""
    frame: dict = {"tag": name}
    if name in _SCALES:
        frame["scale"] = _SCALES[name]
    if name in ("b", "strong"):
        frame["bold"] = True
    if name in ("i", "em"):
        frame["italic"] = True
    attrs = {}
    for match in _ATTR.finditer(attributes or ""):
        attrs[match.group(1).lower()] = next(v for v in match.groups()[1:] if v is not None)
    if name == "font":
        if attrs.get("color"):
            frame["color"] = css_color(attrs["color"])
        if attrs.get("face"):
            frame["family"] = attrs["face"].split(",")[0].strip().strip("'\"")
    if attrs.get("bgcolor"):
        frame["background"] = css_color(attrs["bgcolor"])
    style = _style(attrs.get("style", ""))
    if style.get("color"):
        frame["color"] = css_color(style["color"])
    weight = style.get("font-weight", "").lower()
    if weight:
        if weight in ("bold", "bolder"):
            frame["bold"] = True
        elif weight in ("normal", "lighter"):
            frame["bold"] = False
        elif weight.isdigit():
            frame["bold"] = int(weight) >= 600
    slant = style.get("font-style", "").lower()
    if slant:
        frame["italic"] = slant in ("italic", "oblique")
    if style.get("font-family"):
        frame["family"] = style["font-family"].split(",")[0].strip().strip("'\"")
    # QGIS reads a font-size in pt only (px is ignored, Qt's pixel size).
    size = re.fullmatch(r"([0-9.]+)\s*pt", style.get("font-size", "").lower())
    if size:
        try:
            points = float(size.group(1))
            if points > 0:
                frame["points"] = points
        except ValueError:
            pass
    if style.get("background-color") or style.get("background"):
        background = (style.get("background-color") or style.get("background")).strip().lower()
        frame["background"] = "" if background in ("transparent", "none", "") else css_color(background)
    return frame


def _current(stack: List[dict], base_points: Optional[float]) -> Tuple[float, str, str, str]:
    scale, points, color, family, bold, italic, background = 1.0, None, "", "", None, None, ""
    for frame in stack:
        scale *= frame.get("scale", 1.0)
        points = frame.get("points", points)
        color = frame.get("color", color)
        family = frame.get("family", family)
        bold = frame.get("bold", bold)
        italic = frame.get("italic", italic)
        background = frame.get("background", background)  # (the innermost box)
    if points and base_points:
        scale *= points / base_points
    flag = {None: "", True: "1", False: "0"}
    font = f"{family}|{flag[bold]}|{flag[italic]}"
    return round(scale, 4), color, "" if font == "||" else font, background


_SEPARATOR = "\u2028"  # a <br> as Qt keeps it, in the run of the format where it stands


def _late_breaks(runs: List[Run]) -> List[Run]:
    """Line breaks as QGIS 3.44+ draws a <br> (QgsTextDocument): where it
    stands, unless it opens a run of formatting; and at the end of the
    text that follows it in its run - none at the end of the label."""
    out = []
    for position, run in enumerate(runs):
        pieces = run.text.split(_SEPARATOR)
        if len(pieces) == 1:
            out.append(run)
            continue
        text = pieces[0]
        for index, piece in enumerate(pieces[1:], start=1):
            if (index > 1 or pieces[0]) and not text.endswith("\n"):
                text += "\n"  # in place (not where the run starts)
            text += piece
        if position < len(runs) - 1 and not text.endswith("\n"):
            text += "\n"  # the end of the text after a break
        if position == len(runs) - 1 and pieces[-1] == "" and text.endswith("\n"):
            text = text[:-1]  # a <br> ending the label draws nothing
        if text:
            out.append(run._replace(text=text))
    return out


def _late_line_breaks() -> bool:
    """QGIS 3.44 and later move a <br> to the end of the next run."""
    try:
        from qgis.core import Qgis  # pylint: disable=import-outside-toplevel
        return int(Qgis.QGIS_VERSION_INT) >= 34400
    except (ImportError, AttributeError, ValueError):
        return False


@functools.lru_cache(maxsize=4096)
def _parse(text: str, base_points: Optional[float]) -> Tuple[Tuple[Run, ...], int]:
    runs: List[Run] = []
    stack: List[dict] = []
    late = _late_line_breaks()

    def add(chunk):
        if not chunk:
            return
        chunk = html.unescape(chunk)
        scale, color, font, background = _current(stack, base_points)
        if runs and runs[-1][1:] == (scale, color, font, background):
            runs[-1] = runs[-1]._replace(text=runs[-1].text + chunk)
        else:
            runs.append(Run(chunk, scale, color, font, background))

    position = 0
    for match in _TAG.finditer(text):
        add(text[position:match.start()])
        position = match.end()
        closing, name = match.group(1), match.group(2).lower()
        self_closing = bool(match.group(4))
        if name == "br":
            add(_SEPARATOR if late else "\n")
            continue
        if closing:
            index = next((i for i in range(len(stack) - 1, -1, -1) if stack[i]["tag"] == name), None)
            if index is None and name in _SCALES:  # Qt: the innermost size change ends
                index = next((i for i in range(len(stack) - 1, -1, -1) if "scale" in stack[i]), None)
            if index is not None:
                del stack[index]
            if name in ("p", "div") and runs:
                add("\n")
            continue
        if self_closing or name in _VOID:
            continue
        stack.append(_frame(name, match.group(3)))
    add(text[position:])
    if late:
        runs = _late_breaks(runs)
    flags = FLAG_BACKGROUND if any(r.background for r in runs) else 0
    if len(runs) > MAX_SECTIONS:  # the rest keeps the last section's formatting
        head, tail = runs[:MAX_SECTIONS - 1], runs[MAX_SECTIONS - 1:]
        runs = head + [tail[0]._replace(text="".join(r.text for r in tail))]
        flags |= FLAG_TRUNCATED
    return tuple(runs), flags


def source_newlines_dropped(expression: str) -> str:
    """QGIS expression of an HTML label's text with its raw line breaks as
    HTML has them: a space, nothing next to a line break of the markup. (A
    ``\\n`` the parser reads is a real break: the label's wrap character.)"""
    block = r"<br[^>]*>|</?p\b[^>]*>|</?div\b[^>]*>"
    for pattern, by in ((rf"(^|{block})\s*[\r\n]\s*", r"\1"),
                        (rf"\s*[\r\n]\s*($|{block})", r"\1"),
                        (r"\s*[\r\n]\s*", " ")):
        pattern, by = (text.replace("\\", "\\\\") for text in (pattern, by))
        expression = f"regexp_replace({expression}, '{pattern}', '{by}')"
    return expression


def html_runs(text, base_points: Optional[float] = None) -> List[Run]:
    """The runs of an HTML label (``base_points``: the label's size in
    points, for absolute ``font-size`` values)."""
    if text is None:
        return []
    return list(_parse(str(text), float(base_points) if base_points else None)[0])


def html_flags(text, base_points: Optional[float] = None) -> int:
    if text is None:
        return 0
    return _parse(str(text), float(base_points) if base_points else None)[1]


def html_sections(text) -> List[Tuple[str, float]]:
    """``[(text, scale)]`` of an HTML label, consecutive equal scales merged."""
    sections: List[Tuple[str, float]] = []
    for run in html_runs(text):
        if sections and sections[-1][1] == run.scale:
            sections[-1] = (sections[-1][0] + run.text, run.scale)
        else:
            sections.append((run.text, run.scale))
    return sections


def plain_text(text) -> str:
    """The text of an HTML label without its markup (its runs' text; a line
    break as a new line)."""
    return "".join(run.text for run in html_runs(text))


def _run(text, index: int, base_points=None) -> Optional[Run]:
    runs = html_runs(text, base_points)
    return runs[index] if index < len(runs) else None


# Every section field takes the label's base size: an absolute font-size
# starts a run only with it, so fields parsed without it pair up wrongly.
def section_text(text, index: int, base_points=None) -> Optional[str]:
    """None after the last run (a NULL field: not written into the tiles).
    A badge keeps its text too: drawn only where its image is missing."""
    run = _run(text, index, base_points)
    return run.text if run else None


def badge_name(run: Run, style: str = "") -> str:
    """The image name of a badge run: the run itself (``style``: the label's
    format, as rules_exporter.label_format_key; the image is drawn with it),
    so the converter can draw the image from its name."""
    return "|".join([BADGE_PREFIX.rstrip("|"), style, run.background, run.color, run.font,
                     repr(float(run.scale)), run.text])


def parse_badge(name: str) -> Optional[Tuple[str, Run]]:
    """(label format key, run) of a badge name; None if not one."""
    if not isinstance(name, str) or not name.startswith(BADGE_PREFIX):
        return None
    parts = name.split("|", 6)
    if len(parts) != 7:
        return None
    _prefix, style, background, color, font_key, scale, text = parts
    try:
        value = float(scale)
    except ValueError:
        return None
    return style, Run(text, value, color, font_key, background)


def section_badge(text, index: int, base_points=None, style: str = "") -> Optional[str]:
    """The badge image name of run ``index``; None for a plain run."""
    run = _run(text, index, base_points)
    return badge_name(run, style) if run and run.background else None


def run_count(text, base_points=None) -> int:
    """How many sections the label needs."""
    return len(html_runs(text, base_points))


def section_scale(text, index: int, base_points=None) -> Optional[float]:
    """None: the label's size (1)."""
    run = _run(text, index, base_points)
    return run.scale if run and run.scale != 1.0 else None


def section_color(text, index: int, base_points=None) -> Optional[str]:
    run = _run(text, index, base_points)
    return (run.color or None) if run else None


def section_font(text, index: int, base_points=None) -> Optional[str]:
    run = _run(text, index, base_points)
    return (run.font or None) if run else None


def font_key_parts(key: str) -> Tuple[str, Optional[bool], Optional[bool]]:
    """(family or "", bold or None, italic or None) of a run's font key."""
    family, bold, italic = (str(key or "").split("|") + ["", "", ""])[:3]
    flag = {"1": True, "0": False}
    return family, flag.get(bold), flag.get(italic)


def format_expression(color=None, fonts: Optional[list] = None, sections: int = MAX_SECTIONS,
                      badges: Optional[set] = None, badge_scale=None) -> list:
    """MapLibre ``text-field`` drawing the stored sections. ``color``: the
    label's ``text-color`` (a section without its own colour); ``fonts``:
    ``text-font`` per run font key (a ``match`` on the section's font field
    is built from it), None: the label's font for every section;
    ``sections``: as many as the dataset's longest label uses (each costs
    every label of the layer its layout time); ``badges``: the sections
    that hold a badge in some label (an image section after their text,
    the text drawn only without a badge), ``badge_scale`` its font-scale
    (MapLibre scales images in text by text-size / 24: drawn at 24 px)."""
    expression: list = ["format"]
    for index in range(max(1, min(MAX_SECTIONS, sections))):
        if badges and index in badges:
            badge = ["get", BADGE_FIELD.format(index)]
            text = ["case", ["has", BADGE_FIELD.format(index)], "",
                    ["coalesce", ["get", TEXT_FIELD.format(index)], ""]]
            expression += [text, _section_options(index, color, fonts),
                           ["image", ["coalesce", badge, ""]],
                           {"font-scale": badge_scale if badge_scale is not None else 1,
                            "vertical-align": "center"}]
            continue
        expression += [["coalesce", ["get", TEXT_FIELD.format(index)], ""],
                       _section_options(index, color, fonts)]
    return expression


def _section_options(index: int, color, fonts) -> dict:
    options: dict = {"font-scale": ex.to_number(["get", SCALE_FIELD.format(index)], 1)}
    if color is not None:
        options["text-color"] = ["to-color", ["get", COLOR_FIELD.format(index)], color]
    if fonts:
        options["text-font"] = ["match", ["coalesce", ["get", FONT_FIELD.format(index)], ""],
                                *fonts[:-1], fonts[-1]]
    return options


def register_expression_functions() -> None:
    """``q2vt_html_text/scale/color/font(text, i, base_points)`` and
    ``q2vt_html_flags(text, base_points)`` for the exporter's field
    calculation (idempotent)."""
    from qgis.core import QgsExpression  # pylint: disable=import-outside-toplevel
    from qgis.core import qgsfunction  # pylint: disable=import-outside-toplevel

    # _REGISTERED is empty after a plugin reload: replace the old module's
    # functions (another signature).
    if _REGISTERED and QgsExpression.isFunctionName("q2vt_html_badge"):
        return
    for name in ("q2vt_html_text", "q2vt_html_scale", "q2vt_html_color", "q2vt_html_font",
                 "q2vt_html_flags", "q2vt_html_badge", "q2vt_html_count"):  # an older registration
        if QgsExpression.isFunctionName(name):
            QgsExpression.unregisterFunction(name)

    # The legacy ``args=2`` form crashes QGIS 3.34; arguments come evaluated.
    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_text(text, index, base_points=None):
        return section_text(text, int(index), base_points)

    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_scale(text, index, base_points):
        return section_scale(text, int(index), base_points)

    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_color(text, index, base_points=None):
        return section_color(text, int(index), base_points)

    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_font(text, index, base_points=None):
        return section_font(text, int(index), base_points)

    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_flags(text, base_points=None):
        return html_flags(text, base_points) or None

    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_badge(text, index, base_points=None, style=""):
        return section_badge(text, int(index), base_points, str(style or ""))

    @qgsfunction(group="Custom", referenced_columns=[])
    def q2vt_html_count(text, base_points=None):
        return run_count(text, base_points)

    # QGIS keeps only a pointer: without a reference the functions are
    # garbage collected and the next evaluation crashes.
    _REGISTERED.clear()
    _REGISTERED.extend([q2vt_html_text, q2vt_html_scale, q2vt_html_color, q2vt_html_font,
                        q2vt_html_flags, q2vt_html_badge, q2vt_html_count])


_REGISTERED: list = []
