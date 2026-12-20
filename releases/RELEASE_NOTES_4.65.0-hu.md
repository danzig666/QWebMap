# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.65.0)](https://github.com/danzig666/QWebMap/releases/tag/v4.65.0)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.65.0**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.65.0 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Változott
- **A kizoomolt nézet ablaka közérthető lett.** *Map* fül → **Speed when zoomed out…** (eddig *Zoomed-out load…*): egyetlen kérdéssel nyílik, *What should visitors see when zoomed out?*: **Leave it as it is**, **Balanced (recommended)** vagy **As fast as possible**. Minden válasz mellett ott van, kb. mennyit tölt be egyszerre a látogató, alatta pedig szavakkal, mi változik rétegenként ("appears when zoomed in to 1:18 000"). Az *Apply* végrehajtja.
- **Choose layer by layer…**: minden réteg, az okkal, amiért lassú ("40 000 areas: too small to see until 1:18 000"), és három egyszerű beállítással: milyen méretaránytól **jelenik meg** (*Appears*), kizoomolva **könnyebben rajzolódik-e** (*Drawn when zoomed out*: *Every single feature* = minden elem külön, vagy könnyebben: *Merged together* = összevonva, illetve *As a picture* = képként, **until** egy méretarányig), és milyen méretaránytól jelennek meg **a feliratai** (*Its labels appear*). Nincsenek jelölőnégyzetek: ami be van állítva, az érvényesül. A méretarányok a QGIS írásmódjával szerepelnek, a zoomszint a súgóbuborékban. A csúszka újra javaslatot tesz, a "show more"-tól a "faster map"-ig.
- **Exportálás előtt** a lassú térképre rövid kérdés figyelmeztet Now/After sávokkal: a **Make it fast (recommended)** egy kattintással alkalmazza a javaslatot és exportál, a **Let me choose…** megnyitja az ablakot, a **Keep everything** változatlanul exportál.
