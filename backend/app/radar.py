"""SEAP radar: pulls public contract notices (anunțuri de participare) into SQLite.

The site's search UI calls a public JSON endpoint. It caps `total` at 3000 and ignores
CPV filters server-side, so we page through 30-day windows and filter locally.

Direct acquisitions (achiziții directe) live behind a different catalogue and are added
separately once their endpoint is confirmed.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

import httpx

from .db import connect

API = "https://www.e-licitatie.ro/api-pub/NoticeCommon/GetCNoticeList/"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) printquote/1.0",
    "Origin": "https://www.e-licitatie.ro",
    "Referer": "https://www.e-licitatie.ro/pub/notices/contract-notices/list/2/1",
}


def _post(body: dict, timeout: float = 45.0, attempts: int = 3) -> dict:
    last: Exception | None = None
    for i in range(attempts):
        try:
            r = httpx.post(API, json=body, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise last if last else RuntimeError("SEAP request failed")


def _page(days: int, page: int) -> dict:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    return _post({
        "sysNoticeTypeIds": [2],          # anunț de participare
        "sortProperties": [],
        "pageSize": 100,
        "hasUnansweredQuestions": False,
        "startPublicationDate": start.isoformat().replace("+00:00", "Z"),
        "endPublicationDate": end.isoformat().replace("+00:00", "Z"),
        "pageIndex": page,
    })


def sync(days: int = 30, max_pages: int = 40) -> dict:
    items, total, page = [], 0, 0
    while page < max_pages:
        r = _page(days, page)
        total = r.get("total", 0)
        batch = r.get("items") or []
        items.extend(batch)
        if not batch or len(items) >= total:
            break
        page += 1

    con = connect()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for it in items:
        cpv = (it.get("cpvCodeAndName") or "").strip()
        con.execute(
            """INSERT INTO tenders (id, notice_no, title, cpv, cpv_prefix, value, authority,
                                    published, deadline, fetched_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 title=excluded.title, value=excluded.value, deadline=excluded.deadline,
                 fetched_at=excluded.fetched_at""",
            (it.get("cNoticeId"), it.get("noticeNo"), it.get("contractTitle") or "",
             cpv, cpv[:2], it.get("estimatedValueRon") or 0.0,
             it.get("contractingAuthorityNameAndFN") or "",
             (it.get("noticeStateDate") or "")[:10],
             (it.get("minTenderReceiptDeadline") or "")[:10], now),
        )
    con.commit()
    stored = con.execute("SELECT COUNT(*) FROM tenders").fetchone()[0]
    con.close()
    return {"fetched": len(items), "reported_total": total, "stored": stored}


def search(cpv: list[str] | None = None, q: str = "", min_value: float = 0.0,
           deadline_days: int | None = None, limit: int = 200) -> list[dict]:
    sql = "SELECT * FROM tenders WHERE value >= ?"
    args: list = [min_value]
    if cpv:
        sql += f" AND cpv_prefix IN ({','.join('?' * len(cpv))})"
        args += cpv
    if q:
        sql += " AND (title LIKE ? OR authority LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if deadline_days is not None:
        horizon = (datetime.now(timezone.utc) + timedelta(days=deadline_days)).strftime("%Y-%m-%d")
        sql += " AND deadline != '' AND deadline <= ?"
        args.append(horizon)
    sql += " ORDER BY value DESC LIMIT ?"
    args.append(limit)
    con = connect()
    rows = con.execute(sql, args).fetchall()
    con.close()
    return [dict(r) for r in rows]
