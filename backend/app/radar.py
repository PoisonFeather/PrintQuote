"""SEAP radar: contract notices, direct acquisitions and advertising notices.

Three public endpoints, no login. All of them cap results (2,000–3,000) and ignore CPV
filters server-side, so we page through date windows and filter locally.

  CN   /api-pub/NoticeCommon/GetCNoticeList/                       (~833/month)
  DA   /api-pub/DirectAcquisitionCommon/GetDirectAcquisitionList/  (~40-50k/month)
  ADV  /api-pub/AdvNoticeCommon/GetAdvNoticeList/                  (~9.4k/month, intent)
"""
from __future__ import annotations

import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx

from .db import connect

BASE = "https://www.e-licitatie.ro"
API_CN = BASE + "/api-pub/NoticeCommon/GetCNoticeList/"
API_DA = BASE + "/api-pub/DirectAcquisitionCommon/GetDirectAcquisitionList/"
API_ADV = BASE + "/api-pub/AdvNoticeCommon/GetAdvNoticeList/"

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) printquote/1.0",
    "Origin": BASE,
    "Referer": BASE + "/",
}

TZ = timezone(timedelta(hours=2))  # SEAP compares dates in +02:00


def _post(url: str, body: dict, timeout: float = 45.0, attempts: int = 3) -> dict:
    last: Exception | None = None
    for i in range(attempts):
        try:
            r = httpx.post(url, json=body, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.2 * (i + 1))
    raise last if last else RuntimeError("SEAP request failed")


def _upsert(rows: list[tuple]) -> None:
    if not rows:
        return
    con = connect()
    con.executemany(
        """INSERT INTO tenders (id, source, state, notice_no, title, cpv, cpv_prefix, value,
                               authority, published, deadline, fetched_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             state=excluded.state, title=excluded.title, value=excluded.value,
             deadline=excluded.deadline, fetched_at=excluded.fetched_at""",
        rows,
    )
    con.commit()
    con.close()


def _row(source: str, uid, notice_no, title, cpv, value, authority, published, deadline,
         now, state="") -> tuple:
    cpv = (cpv or "").strip()
    return (f"{source}:{uid}", source, state, notice_no or "", (title or "").strip(), cpv,
            cpv[:2], float(value or 0), (authority or "").strip(), (published or "")[:10],
            (deadline or "")[:10], now)


def sync_cn(days: int = 30, max_pages: int = 40) -> int:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    rows, page, total = [], 0, 0
    while page < max_pages:
        r = _post(API_CN, {
            "sysNoticeTypeIds": [2], "sortProperties": [], "pageSize": 100,
            "hasUnansweredQuestions": False,
            "startPublicationDate": start.isoformat().replace("+00:00", "Z"),
            "endPublicationDate": end.isoformat().replace("+00:00", "Z"),
            "pageIndex": page,
        })
        total = r.get("total", 0)
        batch = r.get("items") or []
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for it in batch:
            rows.append(_row("cn", it.get("cNoticeId"), it.get("noticeNo"),
                             it.get("contractTitle"), it.get("cpvCodeAndName"),
                             it.get("estimatedValueRon"), it.get("contractingAuthorityNameAndFN"),
                             it.get("noticeStateDate"), it.get("minTenderReceiptDeadline"), now))
        if not batch or len(rows) >= total:
            break
        page += 1
    _upsert(rows)
    return len(rows)


def _da_day(day) -> list[tuple]:
    start, end = f"{day}T00:00:00+02:00", f"{day}T23:59:59+02:00"
    rows, page = [], 0
    while page < 25:
        r = _post(API_DA, {
            "pageSize": 100, "pageIndex": page, "showOngoingDa": True,
            "sysDirectAcquisitionStateId": None, "finalizationDateStart": None,
            "finalizationDateEnd": None, "publicationDateStart": start,
            "publicationDateEnd": end, "sortProperties": [],
        })
        batch = r.get("items") or []
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for it in batch:
            state = (it.get("sysDirectAcquisitionState") or {}).get("text") or ""
            rows.append(_row("da", it.get("directAcquisitionId"), it.get("uniqueIdentificationCode"),
                             it.get("directAcquisitionName"), it.get("cpvCode"),
                             it.get("estimatedValueRon"), it.get("contractingAuthority"),
                             it.get("publicationDate"), it.get("supplierDecisionDeadline"),
                             now, state))
        if len(batch) < 100:
            break
        page += 1
    return rows


def sync_da(days: int = 30, workers: int = 4) -> int:
    today = datetime.now(TZ).date()
    dates = [today - timedelta(days=back) for back in range(days)]
    rows: list[tuple] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for part in ex.map(_da_day, dates):
            rows.extend(part)
    _upsert(rows)
    return len(rows)


def _adv_window(bounds: tuple[str, str]) -> list[tuple]:
    start, end = bounds
    rows, page = [], 0
    while page < 25:
        r = _post(API_ADV, {
            "pageIndex": page, "pageSize": 100, "publicationDateStart": start,
            "publicationDateEnd": end, "sysNoticeStateId": 2,
        })
        batch = r.get("items") or []
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for it in batch:
            state = (it.get("sysNoticeState") or {}).get("text") or ""
            rows.append(_row("adv", it.get("advNoticeId"), it.get("noticeNo"),
                             it.get("contractObject"), it.get("cpvCode"), it.get("estimatedValue"),
                             it.get("contractingAuthority"), it.get("publicationDate"),
                             it.get("tenderReceiptDeadline"), now, state))
        if len(batch) < 100:
            break
        page += 1
    return rows


def sync_adv(days: int = 30, workers: int = 4) -> int:
    today = datetime.now(TZ).date()
    windows = [(f"{today - timedelta(days=back + 6)}T00:00:00+02:00",
                f"{today - timedelta(days=back)}T23:59:59+02:00")
               for back in range(0, days, 7)]
    rows: list[tuple] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for part in ex.map(_adv_window, windows):
            rows.extend(part)
    _upsert(rows)
    return len(rows)


def sync_all(days: int = 30) -> dict:
    out = {"cn": sync_cn(days), "da": sync_da(days), "adv": sync_adv(days)}
    # Keep only what can still be bid on: expired and in-evaluation rows are dead weight.
    out["purged"] = purge_stale()
    con = connect()
    out["stored"] = con.execute("SELECT COUNT(*) FROM tenders").fetchone()[0]
    out["by_source"] = {r["source"]: r["n"] for r in
                        con.execute("SELECT source, COUNT(*) n FROM tenders GROUP BY source")}
    con.close()
    return out


# Titles that talk about web/online advertising, not printed work: the word "banner"
# alone pulls in "banner pe pagina www...". Matched like keywords (word boundaries).
DEFAULT_EXCLUDES = [
    "web", "website", "www", "online", "social media", "facebook", "instagram",
    "newsletter", "hosting", "domeniu", "spot publicitar", "radio", "televiziune",
    "postare", "comunitate online",
    # IT consumables match "tipărire" only because the printer prints:
    "toner", "tonere", "cartus", "cartuse", "imprimanta", "imprimante", "multifunctional",
]


def _norm(text: str) -> str:
    """Lowercase, strip diacritics and punctuation: 'Tipărire' -> 'tiparire'."""
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _kw_pattern(keyword: str):
    """Word-level matcher.

    Short keywords match whole words only ('cana' must not hit 'canalizare'); from six
    characters up they match word prefixes, so 'printare' also finds 'printarea'.
    """
    k = _norm(keyword)
    if not k:
        return None
    esc = re.escape(k)
    tail = "" if len(k) >= 6 else r"(?!\w)"
    return re.compile(r"(?<!\w)" + esc + tail)


def _score_keywords(item: dict, patterns: list[tuple[str, re.Pattern]]) -> list[str]:
    hay = _norm(f"{item.get('title', '')} {item.get('cpv', '')} {item.get('authority', '')}")
    return [raw for raw, pat in patterns if pat.search(hay)]


def _decorate(item: dict) -> dict:
    """Add the verified SEAP detail URL for one tender row."""
    item = dict(item)
    uid = str(item["id"]).split(":", 1)[1]
    if item["source"] == "cn":
        item["url"] = (f"{BASE}/pub/notices/c-notice/v2/view/{uid}"
                       f"?noticeNo={item['notice_no']}")
    elif item["source"] == "da":
        item["url"] = f"{BASE}/pub/direct-acquisition/view/{uid}"
    else:
        item["url"] = f"{BASE}/pub/notices/adv-notices/view/{uid}"
    return item


def score_items(items: list[dict], keywords: list[str] | None) -> list[dict]:
    """Attach `matches`/`score` to already-fetched rows (used by the PDF export)."""
    patterns = [(k, pat) for k in (keywords or []) if (pat := _kw_pattern(k))]
    for it in items:
        it["matches"] = _score_keywords(it, patterns) if patterns else []
        it["score"] = len(it["matches"])
    return items


def get_by_ids(ids: list[str]) -> list[dict]:
    """Rows for an explicit id list, keeping the caller's order (PDF export)."""
    if not ids:
        return []
    con = connect()
    marks = ",".join("?" * len(ids))
    rows = con.execute(f"SELECT * FROM tenders WHERE id IN ({marks})", ids).fetchall()
    con.close()
    by_id = {r["id"]: _decorate(dict(r)) for r in rows}
    return [by_id[i] for i in ids if i in by_id]


def search(cpv: list[str] | None = None, q: str = "", keywords: list[str] | None = None,
           min_value: float = 0.0, max_value: float = 0.0, deadline_days: int | None = None,
           sources: list[str] | None = None, open_only: bool = True,
           limit: int = 200, exclude: list[str] | None = None) -> list[dict]:
    sql = "SELECT * FROM tenders WHERE value >= ?"
    args: list = [min_value]
    if open_only:
        sql += " AND (state = '' OR state != 'Deliberare')"
        # An announcement whose deadline passed cannot be bid on, whatever its state says.
        sql += " AND deadline != '' AND deadline >= date('now')"
    if max_value:
        sql += " AND value <= ?"
        args.append(max_value)
    if cpv:
        sql += f" AND cpv_prefix IN ({','.join('?' * len(cpv))})"
        args += cpv
    if sources:
        sql += f" AND source IN ({','.join('?' * len(sources))})"
        args += sources
    if q:
        sql += " AND (title LIKE ? OR authority LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    excludes = [(k, pat) for k in (DEFAULT_EXCLUDES + (exclude or [])) if (pat := _kw_pattern(k))]
    patterns: list[tuple[str, re.Pattern]] = []
    if keywords:
        # Matching happens in Python so it can ignore diacritics and respect word
        # boundaries ('cana' must not match 'canalizare'); the row count is small.
        patterns = [(k, pat) for k in keywords if (pat := _kw_pattern(k))]
    if deadline_days is not None:
        horizon = (datetime.now(timezone.utc) + timedelta(days=deadline_days)).strftime("%Y-%m-%d")
        sql += " AND deadline != '' AND deadline <= ?"
        args.append(horizon)
    sql += " ORDER BY published DESC, value DESC"
    if not patterns:
        sql += " LIMIT ?"
        args.append(limit)
    con = connect()
    rows = con.execute(sql, args).fetchall()
    con.close()
    items = [_decorate(dict(row)) for row in rows]
    if not patterns:
        for it in items:
            it["matches"] = []
            it["score"] = 0
        return items
    scored, blocked = [], 0
    for it in items:
        hits = _score_keywords(it, patterns)
        if hits and excludes and _score_keywords(it, excludes):
            blocked += 1  # would have matched, but it is web/online advertising
            continue
        if hits:
            it["matches"] = hits
            it["score"] = len(hits)
            scored.append(it)
    scored.sort(key=lambda i: (i["published"], i["value"]), reverse=True)
    scored.sort(key=lambda i: i["score"], reverse=True)
    out = scored[:limit]
    if out:
        out[0]["_blocked"] = blocked  # surfaced so the UI can say what it hid
    return out


def purge_stale() -> int:
    """Drop announcements that can no longer be bid on: deadline passed, or in evaluation."""
    con = connect()
    cur = con.execute(
        """DELETE FROM tenders
           WHERE state = 'Deliberare'
              OR (deadline != '' AND deadline < date('now'))"""
    )
    n = cur.rowcount
    con.commit()
    con.execute("VACUUM")
    con.close()
    return n


if __name__ == "__main__":  # python -m app.radar [days|purge]
    import sys
    arg = sys.argv[1] if len(sys.argv) > 1 else "30"
    print(purge_stale() if arg == "purge" else sync_all(int(arg)))
