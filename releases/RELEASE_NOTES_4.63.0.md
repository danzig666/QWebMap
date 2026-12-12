**QWebMap 4.63.0**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### New
- **Layer blending modes in the web map.** A layer's QGIS blending mode (Multiply, Screen, Overlay, Darken, Lighten, Dodge, Burn, Soft light, Hard light, Difference, Exclusion, Addition) is drawn by the browser, as QGIS draws it: fills and lines of vector layers, rendered raster layers and live web/WMS layers. A hillshade on Multiply over a coloured map is now blended exactly (before, only grey rasters were converted, other modes drawn normally). Markers and labels of a blended layer, and a layer's *feature* blending mode, are drawn normally (reported).
- **MapLibre 6.22** (from 6.14): smoother line dashes along offset lines and no folding back of offset lines at sharp corners; line labels on multi-part lines; faster loading of tiles with large line, fill and point layers; gaps filled from cached tiles while zooming out; terrain and hillshade lighter on the graphics card; fixes for maps that stopped loading on iPhones (Safari in the background, iOS 15 labels), after a graphics reset, and in sandboxed embeds.

### Fixed (outside review)
- Unversioned local export: if an export stopped part-way, a later export could delete a file of yours with the same name as one it had planned to write. Now only files QWebMap actually wrote are ever removed, and files of yours that an export replaces are named in a warning.
- Unversioned local export: a file of the previous export that could not be deleted (for example, in use) was forgotten and stayed for good - such as a withdrawn search index. It is now reported, deleted by the next export, and kept if someone has changed it since.
- The offline ZIP and the MBTiles copy are put in place only once the site folder has been updated, so a failed export no longer leaves a ZIP of a different version than the site.
- Reuse of unchanged layers: changing a project variable whose name starts with `user_`, `_` or `project_` (for example `@user_prefix`) now updates the labels that use it, instead of reusing the old ones. Expressions that read variables by a computed name are always redone.
- Reuse of unchanged layers: changing a variable now redoes only the layers whose styles or labels use it, not every layer.
