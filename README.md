# PrintQuote

Calculator de oferte pentru tipografie, serigrafie și producție publicitară, plus un radar
peste licitațiile publice din SEAP. O singură aplicație FastAPI + SQLite, cu o interfață
HTML/JS fără build step și fără dependențe externe.

![Ofertare](docs/screenshot-ofertare.png)

## Ce face

**Ofertare** — alegi produsul (tricou, hanorac, banner PVC, mesh, autocolant, flyer A5,
roll-up), cantitatea, numărul de culori, urgența și transportul; aplicația descompune
costul (material, cerneală, manoperă, pregătire), aplică discountul de volum și îți arată
prețul final, prețul unitar și marja reală. Oferta se salvează și generează un document
printabil.

**Radar SEAP** — descarcă anunțurile publicate în ultimele zile din SEAP (licitații
publice, achiziții directe și anunțuri de intenție), le ține în SQLite și le filtrează
local pe CPV, cuvinte cheie, valoare și termen. Poți selecta anunțurile relevante și
exporta o listă scurtă în PDF, cu linkuri și observații pentru ședință.

![Radar SEAP](docs/screenshot-radar.png)

## Modelul de cost

```
cost_unitar = material + cerneală/culoare × culori + minute/unitate × tarif_orar / 60
subtotal    = cost_unitar × cantitate + pregătire/culoare × culori
preț        = subtotal × (1 - discount_volum) × (1 + urgență) × (1 + marjă) + transport
```

La produsele pe suprafață (banner, mesh, autocolant) materialul și cerneala sunt **pe m²**,
iar cantitatea e numărul de bucăți — aplicația calculează aria totală.

`marjă %` este adaos pe cost, nu marjă pe preț: 35% adaos înseamnă ~26% marjă reală.

**Prețurile din aplicație sunt valori de pornire.** Se editează direct în UI, la secțiunea
„Prețuri de cost", și rămân salvate în baza de date.

## Pornire rapidă

```bash
docker compose up -d --build     # http://localhost:8900
```

Docker rezolvă căile de bind-mount pe **host**, nu în containerul din care rulezi comanda.
Dacă pornești compose din alt container, dă calea de pe host:

```bash
PRINTQUOTE_HOST_DATA=/srv/printquote/data docker compose up -d
```

Local, fără Docker:

```bash
python3 -m venv .venv
.venv/bin/pip install fastapi "uvicorn[standard]" pydantic pytest httpx
.venv/bin/uvicorn app.main:app --app-dir backend --port 8900
```

Variabile de mediu: `PRINTQUOTE_DB` (implicit `data/printquote.sqlite3`).

## Radar SEAP

Butonul „Sincronizează SEAP" cheamă `POST /api/radar/sync?days=7` și descarcă anunțurile
din fereastra cerută. Sunt trei surse publice, fără login:

- **CN** — anunțuri de participare (licitații publice): `POST /api-pub/NoticeCommon/GetCNoticeList/`
- **DA** — achiziții directe: `POST /api-pub/DirectAcquisitionCommon/GetDirectAcquisitionList/`
- **ADV** — anunțuri de intenție / publicitate: `POST /api-pub/AdvNoticeCommon/GetAdvNoticeList/`

Serverul SEAP ignoră filtrul de CPV și plafonează rezultatele la 2.000–3.000 pe fereastră,
deci paginarea pe zile și filtrarea se fac local. Potrivirea pe cuvinte cheie e
diacritic-insensitivă: cuvintele scurte (< 6 caractere) se potrivesc doar pe cuvânt întreg,
cele lungi și pe prefix („printare" prinde și „printarea").

Implicit radarul caută pe **DA + ADV** (achiziții directe și intenții) — CN-urile se pot
bifa manual, dar au birocrație grea (DUAE, garanții, cerințe de cifră de afaceri).
Lista de cuvinte cheie și excluderile (publicitate online, consumabile de imprimantă) sunt
în `frontend/app.js` (`RADAR_DEFAULTS`) și în `frontend/index.html`.

Fiecare rezultat are butonul **ofertă**, care deschide calculatorul cu clientul și obiectul
licitației precompletate.

## API

| Metodă | Cale | Ce face |
| --- | --- | --- |
| `GET` | `/api/health` | healthcheck |
| `GET` | `/api/products` | catalogul de produse și prețurile |
| `PUT` | `/api/products/{id}` | actualizează prețurile unui produs |
| `POST` | `/api/quote/preview` | calculează o ofertă fără să o salveze |
| `POST` | `/api/quotes` | salvează oferta |
| `GET` | `/api/quotes` | listează ofertele |
| `GET` | `/quote/{id}` | documentul printabil al ofertei |
| `POST` | `/api/radar/sync?days=7` | descarcă anunțurile SEAP |
| `GET` | `/api/radar` | caută în radar (`cpv`, `keywords`, `q`, `min_value`, `max_value`, `deadline_days`, `sources`, `exclude`, `open_only`, `limit`) |
| `POST` | `/api/radar/export.pdf` | exportă anunțurile selectate în PDF |

## Structură

```
backend/
  app/
    main.py        FastAPI: rutele, montarea frontend-ului
    pricing.py     modelul de cost și validarea
    db.py          SQLite: products, quotes, tenders
    radar.py       SEAP: fetch, upsert, căutare, scor pe cuvinte cheie
    pdf_export.py  exportul PDF al listei de anunțuri
  tests/
    test_pricing.py
frontend/
  index.html       o singură pagină, fără build step
  app.js           logica UI + RADAR_DEFAULTS
  style.css
docs/              capturi de ecran
Dockerfile · docker-compose.yml · requirements.txt
```

## Teste

```bash
.venv/bin/python -m pytest -q
```

## Limitări cunoscute

- anunțurile CN nu conțin județul (ar cere un request per anunț);
- achizițiile directe nu au deadline-ul de depunere în toate cazurile, deci filtrul de
  termen se bazează pe ce întoarce SEAP;
- prețurile din catalog sunt valori de pornire, de calibrat pe costurile reale.

## Ce urmează

- import dintr-un mesaj de client („300 tricouri, 2 culori, vineri") în câmpurile formularului;
- sinteză a listei de licitații în limbaj natural;
- rulare programată a sincronizării SEAP.
