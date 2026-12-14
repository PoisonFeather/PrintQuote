"""PDF export for the SEAP radar: a printable shortlist of selected notices.

WeasyPrint renders one HTML template, so the design lives in CSS instead of manual
coordinate maths. Fonts come from the image (fonts-dejavu-core) — the default Helvetica
has no ș/ț, which turns Romanian titles into boxes.
"""
from __future__ import annotations

from datetime import date, datetime

from weasyprint import HTML

SOURCE_LABEL = {"da": "achiziție directă", "adv": "intenție", "cn": "licitație"}
SOURCE_COLOR = {"da": "#1d4ed8", "adv": "#7c3aed", "cn": "#047857"}
DEFAULT_COLOR = "#57534e"


def _ron(value) -> str:
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return "—"
    if v <= 0:
        return "—"
    return f"{v:,.2f}".replace(",", "\u00a0").replace(".", ",").replace("\u00a0", ".") + " RON"


def _days_left(deadline: str) -> int | None:
    if not deadline:
        return None
    try:
        return (date.fromisoformat(deadline[:10]) - date.today()).days
    except ValueError:
        return None


def _date(value) -> str:
    """ISO date (2026-12-14) -> Romanian (14.12.2026)."""
    text = str(value or "")
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return f"{text[8:10]}.{text[5:7]}.{text[:4]}"
    return text


def _date_short(value) -> str:
    """ISO date -> dd.mm (the year is noise for a deadline two weeks out)."""
    text = _date(value)
    return f"{text[:5]}" if len(text) == 10 else text


def _ron_compact(value) -> str:
    """Totals in the header: milioane keeps the stat box on one line."""
    v = float(value or 0)
    if v >= 1_000_000:
        s = f"{v / 1_000_000:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{s} mil. RON"
    return _ron(v)


def _days_text(days: int) -> str:
    return {0: "azi", 1: "mâine"}.get(days, f"{days} zile")


def _trim(text, limit: int) -> str:
    text = str(text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _esc(text) -> str:
    return (str(text or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


CSS = """
@page {
  size: A4;
  margin: 15mm 13mm 17mm 13mm;
  @bottom-left { content: "PrintQuote · radar SEAP"; font-family: "DejaVu Sans", sans-serif;
                 font-size: 7.5pt; color: #a8a29e; }
  @bottom-right { content: "pag. " counter(page) " / " counter(pages);
                  font-family: "DejaVu Sans", sans-serif; font-size: 7.5pt; color: #a8a29e; }
}
* { box-sizing: border-box; }
body { font-family: "DejaVu Sans", sans-serif; color: #1c1917; font-size: 9pt; line-height: 1.35; }
.top { border-bottom: 2.5pt solid #b45309; padding-bottom: 6pt; margin-bottom: 11pt; }
.brand { font-size: 8pt; letter-spacing: 2pt; color: #b45309; font-weight: bold;
         text-transform: uppercase; }
h1 { font-size: 17pt; margin: 3pt 0 2pt; font-weight: bold; letter-spacing: -0.3pt; }
.generated { font-size: 7.5pt; color: #78716c; }
table.stats { width: 100%; border-collapse: separate; border-spacing: 5pt 0; margin: 0 -5pt 11pt; }
table.stats td { width: 25%; background: #faf7f2; border: 0.6pt solid #ece1d1;
                 border-radius: 4pt; padding: 5pt 7pt; vertical-align: top; }
table.stats .v { font-size: 11.5pt; font-weight: bold; color: #1c1917; display: block;
                 white-space: nowrap; }
table.stats .k { font-size: 6.5pt; text-transform: uppercase; letter-spacing: 0.6pt;
                 color: #8a8177; display: block; margin-top: 1pt; }
.card { border: 0.6pt solid #e7e5e4; border-left: 3.5pt solid #57534e; border-radius: 3pt;
        padding: 6pt 9pt 6pt 8pt; margin-bottom: 5pt; break-inside: avoid; }
.head { font-size: 6.5pt; letter-spacing: 0.7pt; text-transform: uppercase; color: #78716c;
        margin-bottom: 2pt; }
.badge { display: inline-block; color: #ffffff; padding: 1pt 4pt; border-radius: 2pt;
         font-size: 6.5pt; font-weight: bold; letter-spacing: 0.5pt; margin-right: 4pt; }
h2 { font-size: 10pt; margin: 1pt 0 2pt; line-height: 1.25; }
.auth { font-size: 8pt; color: #57534e; margin-bottom: 5pt; }
table.meta { width: 100%; border-collapse: collapse; margin-bottom: 3pt; }
table.meta td { vertical-align: top; padding: 0 8pt 0 0; }
table.meta .k { font-size: 6.5pt; text-transform: uppercase; letter-spacing: 0.4pt;
                color: #a8a29e; display: block; }
table.meta .v { font-size: 8.5pt; }
table.meta td:last-child .v { white-space: nowrap; }
.hot { color: #b91c1c; font-weight: bold; }
.link { font-family: "DejaVu Sans Mono", monospace; font-size: 7pt; color: #1d4ed8;
        word-break: break-all; }
.foot { margin-top: 7pt; padding-top: 5pt; border-top: 0.6pt solid #e7e5e4;
        font-size: 7pt; color: #a8a29e; text-align: center; }
.section { font-size: 7pt; letter-spacing: 1.2pt; text-transform: uppercase; color: #8a8177;
           margin: 0 0 5pt; }
table.sum { width: 100%; border-collapse: collapse; font-size: 7.5pt; table-layout: fixed; }
table.sum th:nth-child(1), table.sum td:nth-child(1) { width: 4%; }
table.sum th:nth-child(2), table.sum td:nth-child(2) { width: 15%; }
table.sum th:nth-child(3), table.sum td:nth-child(3) { width: 33%; }
table.sum th:nth-child(4), table.sum td:nth-child(4) { width: 20%; }
table.sum th:nth-child(5), table.sum td:nth-child(5) { width: 17%; }
table.sum th:nth-child(6), table.sum td:nth-child(6) { width: 11%; }
table.sum td { word-break: break-word; overflow-wrap: anywhere; }
table.sum th { text-align: left; font-size: 6.3pt; text-transform: uppercase; letter-spacing: 0.5pt;
               color: #8a8177; border-bottom: 0.9pt solid #d6cdc2; padding: 3pt 4pt; }
table.sum td { padding: 3.5pt 4pt; border-bottom: 0.5pt solid #f0ece7; vertical-align: top; }
table.sum tr:nth-child(even) td { background: #fdfaf6; }
table.sum .num { color: #a8a29e; }
table.sum .val { text-align: right; white-space: nowrap; font-size: 7.2pt;
                 font-variant-numeric: tabular-nums; }
table.sum .term { white-space: nowrap; }
.det { page-break-before: always; }
.legend { margin-top: 12pt; background: #faf7f2; border: 0.6pt solid #ece1d1; border-radius: 4pt;
          padding: 7pt 9pt; font-size: 7.2pt; color: #57534e; line-height: 1.4; }
.legend b { color: #1c1917; }
.chips { display: block; margin: 1pt 0 3pt; }
.chip { display: inline-block; font-size: 6.2pt; background: #f6ece2; color: #8a3d12;
        border-radius: 2pt; padding: 0.6pt 3pt; margin-right: 2pt; }
.obs { margin-top: 5pt; font-size: 6.5pt; color: #b3aca4; }
.obs .dots { display: block; border-bottom: 0.6pt dotted #d6d3d1; height: 9pt; }
"""


def build_pdf(items: list[dict], generated_at: datetime | None = None) -> bytes:
    now = generated_at or datetime.now()
    total_value = sum(float(i.get("value") or 0) for i in items)
    soonest = min((_days_left(i.get("deadline", "")) for i in items
                   if _days_left(i.get("deadline", "")) is not None), default=None)
    sources = sorted({i.get("source", "") for i in items})

    cards, rows = [], []
    for n, it in enumerate(items, 1):
        src = it.get("source", "")
        color = SOURCE_COLOR.get(src, DEFAULT_COLOR)
        days = _days_left(it.get("deadline", ""))
        if days is None:
            termen = _esc(it.get("deadline") or "—")
        elif days < 0:
            termen = f'<span class="hot">expirat · {_date_short(it["deadline"])}</span>'
        elif days <= 3:
            termen = f'<span class="hot">{_days_text(days)} · {_date_short(it["deadline"])}</span>'
        else:
            termen = f'{_days_text(days)} · {_date_short(it["deadline"])}'
        short = _date_short(it.get("deadline")) or "—"
        if days is not None and days >= 0:
            short = f"{_days_text(days)} · {short}"
        rows.append(f"""
      <tr>
        <td class="num">{n}</td>
        <td><span class="badge" style="background:{color}">{_esc(src)}</span>{_esc(it.get("notice_no") or "")}</td>
        <td>{_esc(_trim(it.get("title"), 78))}</td>
        <td>{_esc(_trim(it.get("authority"), 34))}</td>
        <td class="val">{_ron(it.get("value"))}</td>
        <td class="term">{'<span class="hot">' if days is not None and days <= 3 else ''}{short}{'</span>' if days is not None and days <= 3 else ''}</td>
      </tr>""")
        chips = "".join(f'<span class="chip">{_esc(k)}</span>' for k in (it.get("matches") or []))
        cards.append(f"""
    <div class="card" style="border-left-color:{color}">
      <div class="head"><span class="badge" style="background:{color}">{_esc(src)}</span>
        {_esc(it.get("notice_no") or it.get("id"))}</div>
      <h2>{_esc(it.get("title"))}</h2>
      <div class="auth">{_esc(it.get("authority")) or "—"}</div>
      {f'<div class="chips">Potrivit pe: {chips}</div>' if chips else ""}
      <table class="meta"><tr>
        <td style="width:26%"><span class="k">Valoare</span><span class="v">{_ron(it.get("value"))}</span></td>
        <td style="width:18%"><span class="k">CPV</span><span class="v">{_esc((it.get("cpv") or "")[:8]) or "—"}</span></td>
        <td style="width:18%"><span class="k">Publicat</span><span class="v">{_date(it.get("published")) or "—"}</span></td>
        <td style="width:20%"><span class="k">Termen</span><span class="v">{termen}</span></td>
        <td style="width:18%"><span class="k">Sursă</span><span class="v">{_esc(SOURCE_LABEL.get(src, src))}</span></td>
      </tr></table>
      <span class="link">{_esc(it.get("url"))}</span>
      <div class="obs">Observații<span class="dots"></span></div>
    </div>""")

    stat_soonest = "—" if soonest is None else (_days_text(soonest) if soonest >= 0 else "expirat")
    html = f"""<!doctype html><html lang="ro"><head><meta charset="utf-8"><style>{CSS}</style></head>
<body>
  <div class="top">
    <div class="brand">PrintQuote</div>
    <h1>Oportunități SEAP</h1>
    <div class="generated">Listă scurtă generată {now:%d.%m.%Y} la {now:%H:%M} · PrintQuote</div>
  </div>
  <table class="stats"><tr>
    <td><span class="v">{len(items)}</span><span class="k">anunțuri selectate</span></td>
    <td><span class="v">{_ron_compact(total_value)}</span><span class="k">valoare cumulată</span></td>
    <td><span class="v">{", ".join(sources) or "—"}</span><span class="k">surse</span></td>
    <td><span class="v">{stat_soonest}</span><span class="k">cel mai apropiat termen</span></td>
  </tr></table>
  <div class="section">Lista anunțurilor</div>
  <table class="sum">
    <thead><tr><th>#</th><th>Anunț</th><th>Obiect</th><th>Autoritate</th><th>Valoare</th><th>Termen</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
  <div class="legend">
    <b>Cum citim lista</b> — albastru: achiziție directă · violet: anunț de intenție · verde: licitație.
    Termenul scris cu roșu are 3 zile sau mai puțin. Pe pagina următoare, fiecare anunț are linkul
    către SEAP, valoarea estimată și un rând de observații pentru ședință. Termenele se verifică
    pe SEAP înainte de depunere.
  </div>
  <div class="det">
    <div class="section">Detalii</div>
    {"".join(cards)}
  </div>
  <div class="foot">Document generat automat din radarul de licitații. Verifică termenul și caietul
    de sarcini pe SEAP înainte de a depune oferta.</div>
</body></html>"""
    return HTML(string=html).write_pdf()
