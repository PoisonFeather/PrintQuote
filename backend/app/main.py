"""PrintQuote — quote calculator for a print shop (serigraphy, banners, digital).

FastAPI + SQLite + one static page. Prices live in the database and are edited in the UI,
so the app is useful before the shop hands over its real price list.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import radar
from .db import connect
from .pdf_export import build_pdf
from .pricing import Product, compute

ROOT = Path(__file__).resolve().parents[2]
app = FastAPI(title="PrintQuote", version="1.0.0")


def product_from_row(row) -> Product:
    return Product(
        id=row["id"], name=row["name"], unit=row["unit"], material=row["material"],
        ink_per_color=row["ink_per_color"], setup_per_color=row["setup_per_color"],
        labor_min=row["labor_min"], labor_rate=row["labor_rate"], margin_pct=row["margin_pct"],
        min_qty=row["min_qty"], tiers=[tuple(t) for t in json.loads(row["tiers"])],
    )


class QuoteRequest(BaseModel):
    product_id: str
    qty: float = Field(gt=0)
    colors: int = 0
    width_m: float = 0.0
    height_m: float = 0.0
    rush_pct: float = 0.0
    shipping: float = 0.0
    discount_pct: float = 0.0
    client: str = ""
    notes: str = ""


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "printquote"}


@app.get("/api/products")
def products():
    con = connect()
    rows = con.execute("SELECT * FROM products ORDER BY sort, name").fetchall()
    con.close()
    return [{**dict(r), "tiers": json.loads(r["tiers"])} for r in rows]


class ProductUpdate(BaseModel):
    name: str | None = None
    material: float | None = None
    ink_per_color: float | None = None
    setup_per_color: float | None = None
    labor_min: float | None = None
    labor_rate: float | None = None
    margin_pct: float | None = None
    min_qty: float | None = None
    tiers: list[list[float]] | None = None


@app.put("/api/products/{product_id}")
def update_product(product_id: str, body: ProductUpdate):
    con = connect()
    row = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not row:
        raise HTTPException(404, "unknown product")
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if "tiers" in fields:
        fields["tiers"] = json.dumps(fields["tiers"])
    if fields:
        sets = ", ".join(f"{k}=?" for k in fields)
        con.execute(f"UPDATE products SET {sets} WHERE id=?", (*fields.values(), product_id))
        con.commit()
    con.close()
    return {"ok": True}


def _compute(body: QuoteRequest):
    con = connect()
    row = con.execute("SELECT * FROM products WHERE id=?", (body.product_id,)).fetchone()
    con.close()
    if not row:
        raise HTTPException(404, "unknown product")
    return compute(product_from_row(row), qty=body.qty, colors=body.colors,
                   width_m=body.width_m, height_m=body.height_m, rush_pct=body.rush_pct,
                   shipping=body.shipping, discount_pct=body.discount_pct)


@app.post("/api/quote/preview")
def preview(body: QuoteRequest):
    try:
        return _compute(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/quotes")
def save_quote(body: QuoteRequest):
    try:
        result = _compute(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    con = connect()
    cur = con.execute(
        "INSERT INTO quotes (created_at,client,product_id,qty,colors,width_m,height_m,rush_pct,"
        "shipping,discount_pct,notes,breakdown,price) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (datetime.now(timezone.utc).isoformat(timespec="seconds"), body.client, body.product_id,
         body.qty, body.colors, body.width_m, body.height_m, body.rush_pct, body.shipping,
         body.discount_pct, body.notes, json.dumps(result), result["price"]),
    )
    con.commit()
    qid = cur.lastrowid
    con.close()
    return {"id": qid, **result}


@app.get("/api/quotes")
def list_quotes(limit: int = 50):
    con = connect()
    rows = con.execute("SELECT id,created_at,client,product_id,qty,price,notes FROM quotes "
                       "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    return [dict(r) for r in rows]


@app.get("/quote/{quote_id}", response_class=HTMLResponse)
def quote_document(quote_id: int):
    con = connect()
    row = con.execute("SELECT * FROM quotes WHERE id=?", (quote_id,)).fetchone()
    con.close()
    if not row:
        raise HTTPException(404, "unknown quote")
    b = json.loads(row["breakdown"])
    rows = "".join(
        f"<tr><td>{k}</td><td style='text-align:right'>{v:,.2f} RON</td></tr>"
        for k, v in b["cost"].items() if k != "base"
    )
    return f"""<!doctype html><html lang="ro"><head><meta charset="utf-8">
<title>Ofertă #{row['id']} — PrintQuote</title>
<style>
 body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:760px;margin:40px auto;color:#1c1917}}
 h1{{font-size:22px;margin:0 0 4px}} .muted{{color:#78716c;font-size:13px}}
 table{{width:100%;border-collapse:collapse;margin:18px 0}} td,th{{padding:8px 6px;border-bottom:1px solid #e7e5e4;font-size:14px}}
 .total{{font-size:26px;font-weight:700;margin:12px 0}}
 .box{{background:#f5f5f4;padding:14px 16px;border-radius:10px;font-size:14px}}
 @media print{{.noprint{{display:none}} body{{margin:0}}}}
</style></head><body>
<div class="noprint" style="margin-bottom:16px"><button onclick="window.print()">Printează / Salvează PDF</button></div>
<h1>Ofertă #{row['id']}</h1>
<div class="muted">{row['created_at'][:10]} · {row['client'] or 'client nespecificat'}</div>
<h2 style="font-size:16px;margin-top:24px">{b['product_name']}</h2>
<div class="muted">{b['unit_note']} · {row['colors']} { 'culori' if row['colors'] != 1 else 'culoare' }</div>
<table>{rows}</table>
<div class="box">
  <div>Discount volum: <b>{b['discount_pct']:g}%</b> · Urgență: <b>{b['rush_pct']:g}%</b> · Transport: <b>{b['shipping']:,.2f} RON</b></div>
  <div style="margin-top:8px">Preț unitar: <b>{b['unit_price']:,.2f} RON</b> · Marjă reală: <b>{b['margin_real_pct']:g}%</b></div>
</div>
<div class="total">Total: {b['price']:,.2f} RON</div>
{f"<p class='muted'>{row['notes']}</p>" if row['notes'] else ""}
<p class="muted" style="margin-top:28px">Ofertă valabilă 15 zile. Prețuri fără TVA.</p>
</body></html>"""


@app.post("/api/radar/sync")
def radar_sync(days: int = 30):
    try:
        return radar.sync_all(days=days)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"SEAP unavailable: {e}") from e


@app.get("/api/radar")
def radar_search(cpv: str = "", q: str = "", keywords: str = "", min_value: float = 0.0,
                 max_value: float = 0.0, deadline_days: int = 0, sources: str = "",
                 open_only: bool = True, limit: int = 200, exclude: str = ""):
    prefixes = [c.strip() for c in cpv.split(",") if c.strip()]
    kw = [k.strip().lower() for k in keywords.split(",") if k.strip()]
    src = [s.strip() for s in sources.split(",") if s.strip()]
    exc = [k.strip().lower() for k in exclude.split(",") if k.strip()]
    rows = radar.search(cpv=prefixes or None, q=q.strip(), keywords=kw or None,
                        min_value=min_value, max_value=max_value,
                        deadline_days=deadline_days or None, sources=src or None,
                        open_only=open_only, limit=limit, exclude=exc or None)
    blocked = rows[0].pop("_blocked", 0) if rows else 0
    return {"count": len(rows), "items": rows, "blocked": blocked}


class ExportRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    keywords: list[str] = []


@app.post("/api/radar/export.pdf")
def radar_export(body: ExportRequest):
    """Render the selected notices as a printable A4 PDF."""
    items = radar.get_by_ids(body.ids)
    if not items:
        raise HTTPException(404, "niciun anunț găsit pentru selecția trimisă")
    items = radar.score_items(items, body.keywords)
    pdf = build_pdf(items)
    name = f"printquote-radar-{datetime.now():%Y-%m-%d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


app.mount("/", StaticFiles(directory=str(ROOT / "frontend"), html=True), name="static")