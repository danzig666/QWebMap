# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.64.2)](https://github.com/danzig666/QWebMap/releases/tag/v4.64.2)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.64.2**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.64.2 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Javítva
- **Gyorsabb első előnézet** az egyszerű nézetben: megnyitáskor kétszer rajzolódott ki (egyszer, mielőtt a csúszka alatt megjelent a választott nagyítás indoklása, aztán újra a megmaradt méretben). Lassú réteggel, például webes térképréteggel, az előnézet most nagyjából feleannyi idő alatt jelenik meg.
- **A mérés sosem vár sokáig:** a rétegeket egyszer olvassa be a nagyításhoz és az előnézet helyéhez, legfeljebb 3 másodpercig. A lassú adatbázist vagy webszolgáltatást az addig kapott elemekből méri (a csúszka alatti indoklás ezt jelzi).
- **A nagyítás csúszkájának mozgatása vagy az ablak átméretezése** már nem olvassa be újra a rétegeket: az előnézet helyét azonnal kiszámolja a már beolvasottakból. Másik terület vagy más rétegek esetén újra beolvassa őket.

### Változott
- **Kisebb tároló:** a plugin-zipek már nem kerülnek a tárolóba; a Release munkafolyamat minden kiadás zipjét a saját commitjából készíti el, és ugyanúgy csatolja. A klónok és a forráskód-letöltések már nem nőnek minden kiadással.
