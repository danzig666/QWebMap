**QWebMap 4.65.0**

QWebMap started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin, and it installs next to it.

This is the **generic** edition — the one to download. (A special Hungarian zoning-plan edition, not for general use, is released separately with a `-hu` tag.)

### Changed
- **The zoomed-out window is rebuilt in plain words.** *Map* tab → **Speed when zoomed out…** (it was *Zoomed-out load…*) now opens with one question, *What should visitors see when zoomed out?*: **Leave it as it is**, **Balanced (recommended)** or **As fast as possible**. Each answer shows about how much a visitor loads at once, and a list says in words what it changes for each layer ("appears when zoomed in to 1:18 000"). *Apply* does it.
- **Choose layer by layer…** shows every layer with the reason it is slow ("40 000 areas: too small to see until 1:18 000") and three plain settings: the scale it **appears** from, how it is **drawn when zoomed out** (*Every single feature*, or lighter: *Merged together* or *As a picture*, **until** a scale), and the scale **its labels appear** from. No tick boxes: what you set is what is applied. Scales are written as in QGIS; zoom levels are in the tooltips. A slider suggests the rows again, from "show more" to "faster map".
- **Before an export**, a map that would be slow gets a short question with Now/After bars: **Make it fast (recommended)** applies the suggestion and exports in one click, **Let me choose…** opens the window, **Keep everything** exports unchanged.
