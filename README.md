# PrintQuote

Calculator de oferte pentru tipografie / serigrafie / producție publicitară. FastAPI +
SQLite + o singură pagină, fără build step, fără dependențe externe.

**Prețurile din aplicație sunt valori de pornire.** Nu sunt luate din lista reală a
tipografiei — se editează direct în UI, la secțiunea „Prețuri de cost", și rămân salvate
în baza de date. Când apare lista reală, se schimbă doar cifrele.

## Ce face

- alege produsul (tricou, hanorac, banner PVC, mesh, autocolant, flyer A5, roll-up)
- calculează costul descompus: material, cerneală, manoperă, pregătire (site)
- aplică automat discountul pe volum, urgența și transportul
- arată prețul final, prețul unitar și marja reală
- salvează oferta și generează un document printabil (Print → Save as PDF)

## Modelul de cost

```
cost_unitar = material + cerneală/culoare × culori + minute/unitate × tarif_orar / 60
subtotal    = cost_unitar × cantitate + pregătire/culoare × culori
preț        = subtotal × (1 - discount_volum) × (1 + urgență) × (1 + marjă) + transport
```

La produsele pe suprafață (banner, mesh, autocolant) materialul și cerneala sunt **pe m²**,
iar cantitatea e numărul de bucăți; aplicația calculează aria totală.

`marjă %` este adaos pe cost, nu marjă pe preț: 35% adaos înseamnă ~26% marjă reală.

## Rulare

```bash
docker compose up -d --build     # http://localhost:8900
```

Docker rezolvă căile de bind-mount pe **host**, nu în containerul din care rulezi comanda.
Dacă pornești compose din alt container, dă calea de pe host:

```bash
PRINTQUOTE_HOST_DATA=/srv/printquote/data docker compose up -d
```

sau local, fără Docker:

```bash
python3 -m venv .venv && .venv/bin/pip install fastapi "uvicorn[standard]" pydantic pytest httpx
.venv/bin/uvicorn app.main:app --app-dir backend --port 8900
```

## Teste

```bash
.venv/bin/python -m pytest -q
```

## API

- `GET /api/products` · `PUT /api/products/{id}` — catalog și prețuri
- `POST /api/quote/preview` — calculează fără să salveze
- `POST /api/quotes` · `GET /api/quotes` — salvează și listează
- `GET /quote/{id}` — document printabil

## Ce urmează

- modul radar: licitații SEAP + achiziții directe, filtru pe CPV/județ/termen
- import dintr-un mesaj de client („300 tricouri, 2 culori, vineri") în câmpurile formularului
- export PDF nativ, fără dialogul de print
