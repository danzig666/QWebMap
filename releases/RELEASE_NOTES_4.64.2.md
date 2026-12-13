**QWebMap 4.64.2**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Fixed
- **Faster first preview** in the simple view: it was drawn twice when the simple view opened (once before the reasons for the chosen zoom appeared under the slider, then again at the size left after them). With a slow layer, such as a web map layer, the preview now appears in about half the time.

### Changed
- **Smaller repository:** plugin zips are no longer committed; the Release workflow builds each release's zip from its commit and attaches it, as before. Clones and source downloads no longer grow with every release.
