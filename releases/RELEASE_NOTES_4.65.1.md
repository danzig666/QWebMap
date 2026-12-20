**QWebMap 4.65.1**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Changed
- **Speed when zoomed out… → Choose layer by layer…** asks one thing per layer instead of two: **When zoomed out, it is** *Shown in full*, *Hidden*, *Merged together* or *As a picture*, **until** a scale (for example "Hidden until 1:18 000", "Merged together until 1:9 000"). Zoomed in closer than that scale, every feature is drawn. The two-step *Hidden, then merged together / as a picture* names each scale ("hidden until 1:36 000", "a picture until 1:9 000"), and every such row ends with "then in full". The separate *Appears* and *Drawn when zoomed out* columns, which could contradict each other, are gone.
- The list of changes on the first page says "hidden until zoomed in to 1:18 000".
- The tooltips of the choices say when to use which: *Hidden* where the features are specks anyway, *Merged together* / *As a picture* where the overall shape is worth seeing, and what a picture costs.
