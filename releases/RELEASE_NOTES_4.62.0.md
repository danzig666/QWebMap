**QWebMap 4.62.0**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### New
- **Badges in HTML labels.** Parts of an HTML label on a background colour (`<span style="background-color:…">`, e.g. route numbers on their line colour) are drawn as in QGIS: QGIS draws each badge - its text, font, colour and box, with the label's buffer - into an image the web map shows in the line of text. Checked against QGIS 3.44 and 4.4 on one and on several lines. A label whose size changes with the zoom keeps its badges at one size; the OpenLayers viewer draws them as plain text (both reported).
- HTML labels can have **up to 256 differently formatted parts** (was 16), and the style lists only as many as the layer's longest label uses (faster label layout).
- **Finer tile grid for detailed maps.** Maps whose last tile zoom is 18 or more keep their geometry on a twice finer grid: no 1-2 px steps in lines and parcel edges when zoomed in to 20-22.
- **Lighter drawing of outlined polygons.** A fill whose edge a solid outline covers is drawn without MapLibre's extra edge-smoothing pass.

### HTML labels as QGIS 3.44+ draws them
- A `font-size` in **px** is ignored, as QGIS ignores it (only **pt** sizes count).
- **Line breaks (`<br>`)** fall where QGIS 3.44 and later draws them (QGIS's own placement: not always where the `<br>` stands). Labels with `<br>` may break differently from earlier QWebMap versions - as they look in QGIS.
