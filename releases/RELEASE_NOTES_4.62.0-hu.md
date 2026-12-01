# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.62.0)](https://github.com/danzig666/QWebMap/releases/tag/v4.62.0)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.62.0**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.62.0 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Új
- **Jelvények (badge) HTML-feliratokban.** A háttérszínnel kiemelt feliratrészeket (`<span style="background-color:…">`, pl. vonalszámok a vonal színén) úgy rajzolja, mint a QGIS: minden jelvényt - szövegét, betűtípusát, színét és dobozát, a felirat körvonalával - a QGIS rajzolja képpé, amelyet a webtérkép a szövegsorban mutat. QGIS 3.44-gyel és 4.4-gyel összevetve, egy és több soron. Ha a felirat mérete nagyítással változik, a jelvények egy méretűek maradnak; az OpenLayers-nézet egyszerű szövegként rajzolja őket (mindkettő jelezve).
- A HTML-feliratoknak **legfeljebb 256 eltérően formázott része** lehet (eddig 16), és a stílus csak annyit sorol fel, amennyit a réteg leghosszabb felirata használ (gyorsabb feliratelrendezés).
- **Finomabb csemperács a részletes térképekhez.** Ha a térkép utolsó csempe-nagyítása 18 vagy több, a geometria kétszer finomabb rácson marad: 20-22-es nagyításon nincsenek 1-2 pixeles lépcsők a vonalakban és telekhatárokon.
- **Könnyebb rajzolás körvonalas poligonoknál.** Ha a kitöltés szélét tömör körvonal fedi, a MapLibre külön élsimító menete elmarad.

### HTML-feliratok úgy, ahogy a QGIS 3.44+ rajzolja
- A **px**-ben megadott `font-size`-t figyelmen kívül hagyja, ahogy a QGIS is (csak a **pt** számít).
- A **sortörések (`<br>`)** oda kerülnek, ahová a QGIS 3.44 és újabb rajzolja őket (a QGIS saját elhelyezése: nem mindig a `<br>` helyén). A `<br>`-t tartalmazó feliratok másképp törhetnek, mint a korábbi QWebMap-verziókban - úgy, ahogy a QGIS-ben látszanak.
