**QWebMap 4.61.4**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### QGIS 4.4
- Tested with **QGIS 4.4.0** (the automatic tests now run on it, on Ubuntu 26.04 and Debian 13).
- **The Publish window could fail to open** on QGIS 4.4: working out the area's size in degrees raised a coordinate-transform error. It is now computed without one.
- **A map of a single point or of one straight east-west line** stopped the export on QGIS 4.4 (Debian): its tile archive had an area without width or height. It now gets a small one, and the optional QGIS layer file of the export never stops it.
- Projects in **ESRI:102113** are recognised as Web Mercator again (newer PROJ describes it differently).

### Plugin portal
- The plugin now passes the security check of the QGIS plugin portal (Bandit, high severity): no hidden text-direction characters in the source, and the hash functions of the bundled S3 library that are not used for security say so.
