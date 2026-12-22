**QWebMap 4.65.3**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Fixed
A review of the whole code. Most of these need a particular style, data or setting to show.

**Speed when zoomed out**
- The estimate and the suggestions follow each layer's own QGIS scale limits: a layer that QGIS already hides is no longer counted, and no scale is suggested where the layer is not shown at all.
- A layer kept as it is keeps its settings when the window is closed, also when its scale is outside the map's zooms.
- Merged areas no longer appear in the most detailed tiles, and rules that start above the last tile zoom stay visible when zooming in further.

**Publish window**
- A layer whose file cannot be reached for the moment keeps its popup, search, filter, height and parcel report settings.
- Saving the project also saves what is set in the open window, and changes made there mark the project as changed.
- Renamed or reordered layers, groups and map themes are followed while the window is open. Two groups of the same name keep their own settings.
- An extent reaching beyond what a web map can show is cut to it.
- The preview shows the right scale for projects in degrees.

**Publishing**
- Rasters: changed "no data" settings and changed virtual rasters (VRT) are published again instead of an older cached copy.
- An upload that fails stops at once instead of sending the remaining files first.
- Parcel report and street search work with geometry collections and curved shapes; addresses outside the projection's area are skipped.

**Shapes, lines and symbols**
- Symbols sized or coloured by the QGIS assistant are drawn with the right size and colour (some markers were invisible).
- Opacity from the data reaches large markers, centroid fills, outlines, arrows and line effects.
- A line offset from the data replaces the fixed one instead of being added to it; a trim set only from the data is drawn.
- Hatches in map units follow an angle and distance from the data.
- Sizes in pixels read from the data are pixels, no longer millimetres.
- A large marker keeps its shadow or glow when zoomed in.
- Hatches and marker lines of features beyond the projection's area no longer stop the export.
- Hatches, trims and moved labels that read a field work when only the fields the style needs are exported.
- Custom dashes keep their length on lines whose width comes from the data, and a marker's outline keeps its width when its size does.
- When one of several values from the data is empty, only that one falls back to the fixed setting.

**Labels**
- Road shields and other label backgrounds made of a marker symbol or an SVG are drawn at the size QGIS gives them, around the text.
- The line height of the text format is used.
- Text opacity no longer fades the label's buffer. A buffer in percent follows a text size from the data, and the buffer's on/off and opacity can come from the data.
- Bold, italic and font style from the data are drawn. Label settings from the data that the web map cannot follow are now listed as warnings.
- Line breaks in the source text of HTML labels are spaces, as in QGIS.

**Data and repeated exports**
- Rules, labels and links that use `$id` or `@id` pick the right features (after an export step they could mean another feature).
- `represent_value()` gives the description shown in QGIS, not the stored code.
- Layers whose own `fid` column has repeated values or text are exported (all their features were lost).
- A second export no longer reuses old results when an expression depends on the time, a raster, a file, the project's colours or a function of your own, or when a GeoPackage view's tables were edited.

**Web map**
- When a basemap cannot be loaded, other changes no longer ask for it again and again; choosing it again tries again.
- A filter no longer hides a searched feature because its popup does not show the filtered field.
- The legend shows a layer's rules also where the layer is drawn as a picture.
- When a drawing is full, the line being drawn is kept.
- Text in braces, such as a QGIS `uuid()`, is shown in the preview popups.
