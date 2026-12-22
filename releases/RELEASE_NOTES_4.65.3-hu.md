# ⚠️ NOT FOR GENERAL USE

**This is a special edition for Hungarian zoning plans (HÉSZ, `szab_ov` layer conventions), made for one office's own projects. If you are not sure you need it, you don't.**

## 👉 [Download the generic edition instead (QWebMap 4.65.3)](https://github.com/danzig666/QWebMap/releases/tag/v4.65.3)

or always the newest generic version: [latest release](https://github.com/danzig666/QWebMap/releases/latest).

---
**QWebMap HÉSZ 4.65.3**

QWebMap (formerly QGIS2VectorTiles (fork)) started as a fork of [GallPeters/QGIS2VectorTiles](https://github.com/GallPeters/QGIS2VectorTiles) by Jossef Kanter. It is not an official release of the original plugin.

Ez a **magyar HÉSZ változat** (`hu-hesz` ág): a generikus 4.65.3 minden funkciója, plusz a magyar
településrendezési terv előbeállítása. Leírás: `docs/hu/HESZ.md`.

### Javítva
A teljes kód átnézése. A legtöbb hiba csak bizonyos stílusnál, adatnál vagy beállításnál jelentkezett.

**Speed when zoomed out**
- A becslés és a javaslatok követik a rétegek saját QGIS méretarány-korlátait: a QGIS által már elrejtett réteg nem számít bele, és nincs javaslat olyan méretarányra, ahol a réteg nem is látszik.
- A változatlanul hagyott réteg megtartja a beállításait az ablak bezárásakor, akkor is, ha a méretaránya a térkép nagyításain kívül esik.
- Az összevont területek nem jelennek meg a legrészletesebb csempéken, és az utolsó csempeszint felett kezdődő szabályok további nagyításkor is látszanak.

**Publish ablak**
- Az éppen nem elérhető fájlú réteg megtartja a felugró ablak, a keresés, a szűrés, a magasság és a telekjelentés beállításait.
- A projekt mentése a nyitott ablak beállításait is menti, az ott végzett módosítás pedig változottnak jelöli a projektet.
- A nyitott ablak követi az átnevezett vagy átrendezett rétegeket, csoportokat és térképtémákat. Két azonos nevű csoport külön beállítást kap.
- A webtérképen nem ábrázolható területre is átnyúló kiterjedés le van vágva.
- Az előnézet fokban mért projektnél is a jó méretarányt mutatja.

**Közzététel**
- Raszterek: a módosított „nincs adat” beállítás és a megváltozott virtuális raszter (VRT) újra elkészül, nem a régi gyorsítótárazott példány kerül ki.
- A hibás feltöltés azonnal megáll, nem küldi el előbb a többi fájlt.
- A telekjelentés és az utcakeresés geometriagyűjteményekkel és íves alakzatokkal is működik; a vetület területén kívüli címek kimaradnak.

**Alakzatok, vonalak, jelek**
- A QGIS asszisztenssel méretezett vagy színezett jelek jó mérettel és színnel jelennek meg (néhány jel láthatatlan volt).
- Az adatból vett átlátszóság a nagy jelekre, súlyponti jelekre, körvonalakra, nyilakra és vonaleffektekre is érvényes.
- Az adatból vett vonaleltolás a rögzített helyébe lép, nem adódik hozzá; a csak adatból megadott vonalvágás is megjelenik.
- A térképi egységű sraffozás követi az adatból vett szöget és távolságot.
- Az adatból vett, képpontban megadott méret képpont, nem milliméter.
- A nagy jel nagyításkor is megtartja az árnyékát vagy ragyogását.
- A vetület területén túlnyúló elemek sraffozása és jelvonala nem állítja le az exportot.
- A mezőt olvasó sraffozás, vonalvágás és elmozgatott felirat akkor is működik, ha csak a stílushoz szükséges mezők kerülnek ki.
- Az egyéni szaggatás megtartja a hosszát az adatból vett szélességű vonalakon, és a jel körvonala is a szélességét, ha a jel mérete adatból jön.
- Ha több adatból vett érték közül egy üres, csak az az egy veszi fel a rögzített beállítást.

**Feliratok**
- Az útszámpajzs és más, jelből vagy SVG-ből készült feliratháttér a QGIS szerinti méretben, a szöveg köré kerül.
- A szövegformátum sormagassága érvényesül.
- A szöveg átlátszósága nem halványítja a felirat körvonalát (buffer). A százalékos buffer követi az adatból vett szövegméretet, a buffer be- és kikapcsolása és átlátszósága is jöhet adatból.
- Az adatból vett félkövér, dőlt és betűstílus megjelenik. A webtérképen nem követhető, adatból vett feliratbeállítások figyelmeztetésként jelennek meg.
- A HTML feliratok forrásszövegének sortörései szóközök, ahogy a QGIS-ben.

**Adatok és ismételt export**
- A `$id` vagy `@id` értéket használó szabályok, feliratok és hivatkozások a jó elemekre vonatkoznak (egy exportlépés után más elemet jelenthettek).
- A `represent_value()` a QGIS-ben látható leírást adja, nem a tárolt kódot.
- Az ismétlődő vagy szöveges értékű saját `fid` oszlopot tartalmazó rétegek is kikerülnek (eddig minden elemük elveszett).
- Az ismételt export nem használ régi eredményt, ha egy kifejezés az időtől, rasztertől, fájltól, a projekt színeitől vagy saját függvénytől függ, vagy ha egy GeoPackage nézet tábláit szerkesztették.

**Webtérkép**
- Ha egy alaptérkép nem tölthető be, más módosítások nem kérik le újra meg újra; ismételt kiválasztása újra próbálja.
- A szűrő nem rejti el a keresett elemet azért, mert a felugró ablaka nem mutatja a szűrt mezőt.
- A jelmagyarázat ott is mutatja a réteg szabályait, ahol a réteg képként jelenik meg.
- Ha a rajz megtelt, a készülő vonal megmarad.
- A kapcsos zárójeles szöveg, például a QGIS `uuid()`, megjelenik az előnézet felugró ablakaiban.
