**QWebMap 4.66.0**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### New
- **Half-transparent layers look as in QGIS.** Where lines cross or areas overlap within a layer, the colour stays even; it used to get darker at every crossing. This also applies to the opacity sliders of the web map. A layer drawing more than 24 fill and line styles at one zoom (for example one with many categories) keeps the old way, to stay fast.
- **Dash pattern and line style from the data.** Each line or outline gets its own dash pattern or pen style (dash, dot, "no"...); before, all of them were drawn with the layer's fixed one. "No" hides the line. A feature without a value takes the layer's own style.

### Changed
- MapLibre 6.23.1 (was 6.22.0): labels and icons set to always show no longer fade in again when their part of the map reloads, details already loaded stay visible while zooming out, no more seams in the hillshade, ground below sea level stays visible in 3D, and memory is freed when layers or maps are removed.

### Fixed
- Dashes that differ from line to line keep their exact length. The browser rounded each pattern to a whole number of line widths, so dashes drifted along the line; this also affected dashed lines with a width from the data.
