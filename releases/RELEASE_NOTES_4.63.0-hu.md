# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.63.0)](https://github.com/danzig666/QWebMap/releases/tag/v4.63.0)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.63.0**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.63.0 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Új
- **Rétegkeverési módok a webtérképen.** A réteg QGIS-beli keverési módját (Szorzás, Képernyő, Átfedés, Sötétítés, Világosítás, Színtartomány-szűkítés, Égetés, Lágy/Kemény fény, Különbség, Kizárás, Összeadás) a böngésző rajzolja, ahogy a QGIS: vektoros rétegek kitöltéseit és vonalait, renderelt raszteres rétegeket és élő web/WMS-rétegeket. A Szorzás módú domborzatárnyékolás színes térkép fölött most pontosan keveredik (eddig csak a szürke rasztereket alakította át, a többi mód normálként rajzolódott). A kevert réteg jelei és feliratai, valamint a réteg *elem*keverési módja normálként rajzolódnak (jelezve).
- **MapLibre 6.22** (6.14 helyett): egyenletesebb szaggatás eltolt vonalakon, éles sarkoknál nem visszahajló eltolt vonalak; feliratok többrészes vonalakon; gyorsabb csempebetöltés nagy vonal-, felület- és pontrétegeknél; kicsinyítéskor a hézagokat tárolt csempék töltik ki; kisebb grafikus terhelés domborzatnál; javítások iPhone-on (Safari a háttérben, iOS 15 feliratok), grafikus újraindulás után és sandboxolt beágyazásban leálló térképekre.

### Javítva (külső átvizsgálás)
- Nem verziózott helyi export: ha egy export félbeszakadt, egy későbbi export törölhette a felhasználó olyan fájlját, amelynek nevét a félbeszakadt export írni tervezte. Most csak a ténylegesen QWebMap által írt fájlokat törli, és az export által felülírt saját fájlokat figyelmeztetésben megnevezi.
- Nem verziózott helyi export: az előző export nem törölhető (pl. használatban lévő) fájlja feledésbe merült és végleg megmaradt - például egy visszavont keresőindex. Most jelzi, a következő export törli, és megtartja, ha valaki időközben módosította.
- Az offline ZIP és az MBTiles-másolat csak a helyszínmappa frissítése után kerül a helyére, így egy sikertelen export nem hagy a helyszíntől eltérő verziójú ZIP-et.
- Változatlan rétegek újrahasználata: a `user_`, `_` vagy `project_` kezdetű projektváltozók (pl. `@user_prefix`) módosítása most frissíti az őket használó feliratokat a régiek újrahasználata helyett. A változót számított névvel olvasó kifejezéseket mindig újra elkészíti.
- Változatlan rétegek újrahasználata: egy változó módosítása most csak azokat a rétegeket készíti újra, amelyek stílusa vagy felirata használja, nem az összeset.
