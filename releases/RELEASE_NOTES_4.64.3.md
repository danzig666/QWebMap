**QWebMap 4.64.3**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Changed
- **An empty map cannot be made:** with no layer ticked to publish and no background map, *Export locally*, *Publish* and the simple view's *Make web map* are grayed out; their tooltip says why. Ticking a layer or choosing a background map turns them on again.
- **Taller field table** in the *Interaction* tab: room for about 12 fields (it was squeezed to its header and a row or two). The tab scrolls when the window is lower.
