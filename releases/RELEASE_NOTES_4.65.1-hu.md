# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.65.1)](https://github.com/danzig666/QWebMap/releases/tag/v4.65.1)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.65.1**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.65.1 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Változott
- **Speed when zoomed out… → Choose layer by layer…**: rétegenként kettő helyett egyetlen kérdés: **When zoomed out, it is** *Shown in full* (teljes egészében látszik), *Hidden* (rejtett), *Merged together* (összevonva) vagy *As a picture* (képként), **until** egy méretarányig (például "Hidden until 1:18 000", "Merged together until 1:9 000"). Ennél közelebb zoomolva minden elem kirajzolódik. A kétlépcsős *Hidden, then merged together / as a picture* mindkét méretaránynál kiírja, mire vonatkozik ("hidden until 1:36 000", "a picture until 1:9 000"), és minden ilyen sor "then in full"-lal zárul. A külön *Appears* és *Drawn when zoomed out* oszlop, amelyek ellentmondhattak egymásnak, megszűnt.
- Az első oldal változáslistája így ír: "hidden until zoomed in to 1:18 000".
- A választási lehetőségek súgóbuborékai megírják, mikor melyik való: *Hidden*, ha az elemek úgyis csak pöttyök, *Merged together* / *As a picture*, ha az összkép kizoomolva is érdekes, és hogy a képnek mi az ára.
