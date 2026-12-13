**QWebMap 4.64.0**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Changed
- **Simple view fits one screen:** no more scrolling. Title and layers are on the left; area, zoom, preview, background and folder on the right; all buttons (Make web map, Open in browser, Open folder, Make a ZIP to send, Close) in one row. A laptop screen of 1366 × 768 is enough.
- **Bigger preview:** the preview of the most detailed zoom fills the right column and grows with the window.
- Explanations moved into tooltips; *ⓘ Advanced settings* next to **Close** lists the advanced settings the project also uses (a click shows them). **Cancel** appears in the same row while the map is being made.
- When nothing can be previewed yet, the preview says why (no layer on the map, or no area yet).
