# 🛒 Lidl Wrapped

Éves összefoglaló a Lidl-vásárlásaidról, a **Lidl Plus** alkalmazásban tárolt digitális nyugták alapján.
Miből hány darabot vettél, mire mennyit költöttél, melyik volt a legnagyobb bevásárlás, mi drágult, mikor
vásárolsz… mindez grafikonokon **és** szöveges riportokban, böngészhető táblázatokkal.

![Összefoglaló](docs/overview.png)

## Gyors kipróbálás (demó adatokkal)

```bash
pip install -r requirements.txt
python -m lidlwrapped demo          # ~300 kitalált nyugta 2025–2026-ra + web/data.js
# majd nyisd meg böngészőben: web/index.html
```

Nem kell hozzá szerver: a `web/index.html` sima fájlként megnyitható, minden statisztika a böngészőben számolódik.
A demó adatoknál a fejlécben egy sárga **DEMÓ ADAT** címke jelenik meg.

## Saját adatok a Lidl Plus API-ból

A Lidl Plus API nem hivatalos. A mobilalkalmazás forgalmából fejtette vissza a nyílt forrású
[Andre0512/lidl-plus](https://github.com/Andre0512/lidl-plus) projekt. Ennek a bejelentkező parancsát
használjuk a refresh token megszerzésére, utána a letöltést a saját kis kliensünk végzi (`lidlwrapped/client.py`).

```bash
# 1) Refresh token (egyszeri; Chrome/Chromium kell hozzá, SMS/e-mail kódot kér)
pip install "lidl-plus[auth]"
lidl-plus --language=hu --country=HU auth
# a kiírt tokent mentsd el:
echo "IDE_A_TOKENT" > data/.refresh_token        # vagy: export LIDL_REFRESH_TOKEN=...

# 2) Nyugták letöltése (lépésenként frissít: a már letöltötteket kihagyja)
python -m lidlwrapped fetch                 # minden nyugta
python -m lidlwrapped fetch --year 2026     # csak egy év

# 3) Felület frissítése
python -m lidlwrapped build
```

Alternatíva: ha a `lidl-plus` CLI-vel már lementetted a nyugtákat
(`lidl-plus ... receipt --all > nyugtak.json`), akkor `python -m lidlwrapped import nyugtak.json`.

> ⚠️ A token, a nyers nyugták (`data/raw/`) és a generált `web/data.js` személyes adatok, ezért
> szerepelnek a `.gitignore`-ban. Ne töltsd fel őket sehova.

A refresh token minden használatkor cserélődik, a `fetch` az újat visszaírja a `data/.refresh_token` fájlba.
Ha lejár, a `fetch` szól, ilyenkor futtasd újra az 1. lépést.

## Mit tud a felület?

| Fül | Tartalom |
|---|---|
| ✨ **Összefoglaló** | Hero összeg, KPI-k az előző évhez viszonyítva, ~18 automatikusan generált szöveges „tény” (kedvenc termék, legnagyobb kosár, legdrágább dolog, leghosszabb Lidl-mentes időszak, sorozat, legnagyobb drágulás, betétdíj-mérleg…), havi és halmozott költés, vásárlási naptár (hőtérkép), kategória-fánk, top 15 termék |
| 🗂️ **Kategóriák** | 26 főkategória és ~80 alkategória (zöldség, gyümölcs, pékáru, tejtermék, hús, felvágott, ital, alkohol, drogéria, háztartás, nonfood…) csempékben; kategória → alkategória lebontás, havi trend, top termékek, a kategória összes terméke, havi halmozott oszlopdiagram, összesítő tábla |
| 🛒 **Termékek** | Miből vettél a legtöbbet (db), mit vettél a legtöbbször, a legdrágább dolgok, mérlegelt áruk (kg), legtöbb kedvezmény, **árváltozások** (drágulás/árcsökkenés), kereshető és szűrhető termékböngésző. Egy termékre kattintva: ártörténet-grafikon és az összes vásárlása |
| 🧾 **Vásárlások** | Kosárméret-eloszlás, átlagos kosár havonta, top 10 legnagyobb és legtöbb tételes vásárlás, kereshető nyugtaböngésző (termékre, dátumra, boltra), a nyugta tételei kategóriákkal |
| 🕒 **Szokások** | Hét napjai (költés és darabszám), nap × óra hőtérkép, óránkénti eloszlás, boltok, fizetési módok, évek összehasonlítása |
| 💸 **Megtakarítás** | Kedvezmények és Lidl Plus kuponok havonta és típusonként, legtöbbet spórolt vásárlások, DRS betétdíj fizetve és visszaváltva, szatyrok |

Éven belül vagy az összes évre együtt is nézhető (fejléc: év választó). Minden grafikon fölé húzva
részletek jelennek meg, a legtöbb elem kattintható. A felület követi a rendszer világos/sötét módját.

![Kategóriák](docs/categories.png)

## Kategorizálás

A nyugtán csak a (gyakran rövidített) terméknév szerepel, ezért a besorolás kulcsszavas szabályokkal
történik (`lidlwrapped/categories.py`): ékezetek nélkül, kisbetűsítve, a Lidl saját márkaneveit
(Pilos, Milbona, Crownfield…) figyelmen kívül hagyva. A szabályok sorrendje számít: az első találat nyer.

A be nem sorolt termékek listája:

```bash
python -m lidlwrapped uncategorized
```

Ezeket a `data/category_overrides.json` fájlban (minta: `data/category_overrides.example.json`)
pontos névvel vagy `regex:` mintával kézzel is besorolhatod, aztán futtasd újra a `build`-et.

## Felépítés

```
lidlwrapped/
  client.py       Lidl Plus API kliens (refresh token → nyugták, v2/v3 végpont-tartalék)
  parse.py        nyers nyugta → egységes formátum (strukturált "itemsLine" ÉS HTML nyugta is)
  categories.py   kategória-szabályok
  demo.py         demó adatgenerátor
  __main__.py     parancssor: fetch / import / demo / build / uncategorized
web/
  index.html, app.js, style.css   statikus felület (Chart.js, offline, vendor/ alatt)
tests/            pytest
```

A Lidl időnként változtat a nyugta-API formátumán. A régebbi válaszban a tételek strukturáltan jönnek
(`itemsLine`), az újabban csak a nyomtatott nyugta HTML-je (`htmlPrintedReceipt`). A `parse.py` mindkettőt
kezeli, a HTML-t `data-art-*` attribútumokkal és sima szöveges formában is. A nyers válaszok változatlanul
megmaradnak a `data/raw/` alatt, így ha a feldolgozás javul, elég újra `build`-et futtatni.

## Tesztek

```bash
pip install pytest && python -m pytest
```

## Jogi megjegyzés

Nem hivatalos, nyílt forrású hobbi eszköz, semmilyen kapcsolatban nem áll a Lidl-lel.
Csak a saját fiókod adataival használd.
