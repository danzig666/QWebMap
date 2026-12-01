# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.61.4)](https://github.com/danzig666/QWebMap/releases/tag/v4.61.4)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.61.4**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.61.4 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### QGIS 4.4
- **QGIS 4.4.0**-val tesztelve (az automatikus tesztek már ezen futnak, Ubuntu 26.04-en és Debian 13-on).
- **A Publish ablak nem nyílt meg** QGIS 4.4-en: a terület fokban számított mérete koordináta-átalakítási hibát adott. Most átalakítás nélkül számolja.
- **Egyetlen pont vagy egy kelet–nyugati egyenes vonal térképe** leállította az exportot QGIS 4.4-en (Debian): a csempearchívum területének nem volt szélessége vagy magassága. Most kap egy kicsit, és az export opcionális QGIS rétegfájlja soha nem állítja le.
- Az **ESRI:102113** vetületű projekteket ismét Web Mercatorként ismeri fel (az újabb PROJ másképp írja le).

### Bővítményportál
- A bővítmény átmegy a QGIS bővítményportál biztonsági ellenőrzésén (Bandit, magas súlyosság): nincs rejtett szövegirány-karakter a forrásban, és a csomagolt S3-könyvtár nem biztonsági célú hash-függvényei ezt jelzik.
