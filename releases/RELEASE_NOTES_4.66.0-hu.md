# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.66.0)](https://github.com/danzig666/QWebMap/releases/tag/v4.66.0)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.66.0**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.66.0 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Újdonságok
- **A félig átlátszó rétegek úgy néznek ki, mint a QGIS-ben.** Ahol egy rétegen belül vonalak kereszteződnek vagy területek fedik egymást, a szín egyenletes marad; eddig minden kereszteződésnél sötétebb lett. Ez a webtérkép átlátszóság-csúszkáira is érvényes. Az egy nagyításon 24-nél több kitöltés- és vonalstílust rajzoló réteg (például sok kategóriával) a régi módon jelenik meg, hogy gyors maradjon.
- **Szaggatás és vonalstílus az adatból.** Minden vonal vagy körvonal a saját szaggatását vagy vonalstílusát kapja (szaggatott, pontozott, „no”...); eddig mind a réteg rögzített stílusával jelent meg. A „no” elrejti a vonalat. Az érték nélküli elem a réteg saját stílusát veszi fel.

### Változások
- MapLibre 6.23.1 (eddig 6.22.0): a mindig látható feliratok és ikonok nem tűnnek elő újra, amikor a térkép egy része újratöltődik; kicsinyítéskor a már betöltött részletek láthatók maradnak; nincsenek illesztési vonalak a domborzatárnyékolásban; a tengerszint alatti terep 3D-ben is látszik; és a rétegek vagy térképek eltávolításakor felszabadul a memória.

### Javítva
- A vonalanként eltérő szaggatás pontosan megtartja a hosszát. A böngésző minden mintát egész számú vonalvastagságra kerekített, így a szaggatás elcsúszott a vonal mentén; ez az adatból vett szélességű szaggatott vonalakat is érintette.
