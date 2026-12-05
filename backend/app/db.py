"""SQLite storage: products (editable prices) and quotes."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

DB = os.environ.get("PRINTQUOTE_DB") or str(Path(__file__).resolve().parents[2] / "data" / "printquote.sqlite3")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  unit TEXT NOT NULL,
  material REAL NOT NULL,
  ink_per_color REAL NOT NULL,
  setup_per_color REAL NOT NULL,
  labor_min REAL NOT NULL,
  labor_rate REAL NOT NULL,
  margin_pct REAL NOT NULL,
  min_qty REAL NOT NULL,
  tiers TEXT NOT NULL,
  sort INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tenders (
  id TEXT PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'cn',
  state TEXT NOT NULL DEFAULT '',
  notice_no TEXT,
  title TEXT NOT NULL,
  cpv TEXT,
  cpv_prefix TEXT,
  value REAL NOT NULL DEFAULT 0,
  authority TEXT,
  published TEXT,
  deadline TEXT,
  fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  client TEXT NOT NULL DEFAULT '',
  product_id TEXT NOT NULL,
  qty REAL NOT NULL,
  colors INTEGER NOT NULL,
  width_m REAL NOT NULL DEFAULT 0,
  height_m REAL NOT NULL DEFAULT 0,
  rush_pct REAL NOT NULL DEFAULT 0,
  shipping REAL NOT NULL DEFAULT 0,
  discount_pct REAL NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '',
  breakdown TEXT NOT NULL,
  price REAL NOT NULL
);
"""

SEED = [
    ("tricou", "Tricou serigrafie", "buc", 22.0, 1.5, 35.0, 0.8, 60.0, 35.0, 24, [[500, 15], [250, 10], [100, 5]]),
    ("hanorac", "Hanorac serigrafie", "buc", 65.0, 2.0, 40.0, 1.2, 60.0, 35.0, 24, [[500, 15], [250, 10], [100, 5]]),
    ("banner_pvc", "Banner PVC 510g", "m2", 45.0, 8.0, 20.0, 2.0, 60.0, 40.0, 1, [[50, 12], [20, 8], [10, 4]]),
    ("mesh", "Mesh pentru gard", "m2", 55.0, 8.0, 25.0, 2.5, 60.0, 40.0, 1, [[50, 12], [20, 8]]),
    ("autocolant", "Autocolant PVC", "m2", 60.0, 10.0, 20.0, 2.0, 60.0, 40.0, 0.5, [[30, 10], [10, 5]]),
    ("flyer_a5", "Flyer A5 150g, 4+4", "buc", 0.35, 0.0, 150.0, 0.05, 60.0, 30.0, 500, [[5000, 18], [2000, 12], [1000, 6]]),
    ("rollup", "Roll-up 85×200 cm", "buc", 180.0, 5.0, 0.0, 10.0, 60.0, 35.0, 1, [[10, 10], [5, 5]]),
]


def connect() -> sqlite3.Connection:
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    # v1 had an INTEGER id and no source column; the tender cache is re-fetchable.
    cols = [r[1] for r in con.execute("PRAGMA table_info(tenders)")]
    if cols and "source" not in cols:
        con.execute("DROP TABLE tenders")
    con.executescript(SCHEMA)
    if cols and "state" not in cols:
        con.execute("ALTER TABLE tenders ADD COLUMN state TEXT NOT NULL DEFAULT ''")
        con.commit()
    if con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        con.executemany(
            "INSERT INTO products (id,name,unit,material,ink_per_color,setup_per_color,labor_min,"
            "labor_rate,margin_pct,min_qty,tiers,sort) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            [(s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], s[9], json.dumps(s[10]), i)
             for i, s in enumerate(SEED)],
        )
        con.commit()
    return con
