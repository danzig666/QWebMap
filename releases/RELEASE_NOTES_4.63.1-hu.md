# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.63.1)](https://github.com/danzig666/QWebMap/releases/tag/v4.63.1)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.63.1**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.63.1 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Javítva
- **Változatlan rétegek újrahasználata:** az a réteg, amelynek stílusa vagy felirata *másik* réteget olvas (`aggregate()`, `get_feature()`, `relation_aggregate()`, `overlay_…()`, `layer_property()`), megtarthatta a másik réteg módosítása előtti értékeket. Az ilyen rétegeket most mindig újra elkészíti (az exportnapló megírja, miért).
