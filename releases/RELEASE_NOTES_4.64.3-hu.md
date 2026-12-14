# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.64.3)](https://github.com/danzig666/QWebMap/releases/tag/v4.64.3)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.64.3**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.64.3 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Változott
- **Üres térkép nem készíthető:** ha egy réteg sincs kijelölve közzétételre és nincs háttértérkép, az *Export locally*, a *Publish* és az egyszerű nézet *Make web map* gombja szürke; a súgóbuborékuk megírja, miért. Egy réteg kijelölése vagy háttértérkép választása újra bekapcsolja őket.
- **Magasabb mezőtáblázat** az *Interaction* fülön: kb. 12 mezőnek van hely (eddig a fejlécére és egy-két sorra szűkült). Alacsonyabb ablakban a fül görgethető.
