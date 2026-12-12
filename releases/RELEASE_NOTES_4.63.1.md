**QWebMap 4.63.1**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Fixed
- **Reuse of unchanged layers:** a layer whose style or labels read *another* layer (`aggregate()`, `get_feature()`, `relation_aggregate()`, `overlay_…()`, `layer_property()`) could keep values from before that other layer changed. Such layers are now always redone (the export log says why).
