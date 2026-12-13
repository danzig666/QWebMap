# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.64.0)](https://github.com/danzig666/QWebMap/releases/tag/v4.64.0)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.64.0**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.64.0 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Változott
- **Az egyszerű nézet elfér egy képernyőn:** nem kell görgetni. Balra a cím és a rétegek, jobbra a terület, a nagyítás, az előnézet, a háttér és a mappa; minden gomb (Make web map, Open in browser, Open folder, Make a ZIP to send, Close) egy sorban. Egy 1366 × 768-as laptopképernyő elég.
- **Nagyobb előnézet:** a legrészletesebb nagyítás előnézete kitölti a jobb oszlopot, és nő az ablakkal.
- A magyarázatok a súgóbuborékokba kerültek; a **Close** melletti *ⓘ Advanced settings* felsorolja, milyen haladó beállításokat használ még a projekt (kattintásra megmutatja őket). Térkép készítése közben ugyanebben a sorban jelenik meg a **Cancel**.
- Ha még nincs mit előnézni, az előnézet megírja, miért (nincs réteg a térképen, vagy még nincs terület).
