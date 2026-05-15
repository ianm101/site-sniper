from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import DB_PATH


SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
  id INTEGER PRIMARY KEY,
  place_id TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  slug TEXT UNIQUE NOT NULL,
  category TEXT,
  phone TEXT,
  email TEXT,
  address TEXT,
  city TEXT,
  lat REAL,
  lng REAL,
  rating REAL,
  review_count INTEGER,
  reviews_json TEXT,
  photo_urls_json TEXT,
  hours_json TEXT,
  has_website INTEGER NOT NULL,
  generated_content_json TEXT,
  preview_url TEXT,
  status TEXT NOT NULL,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def json_text(value: Any) -> str:
    return json.dumps(value if value is not None else [], ensure_ascii=False)


def slug_exists(conn: sqlite3.Connection, slug: str) -> bool:
    row = conn.execute("SELECT 1 FROM leads WHERE slug = ? LIMIT 1", (slug,)).fetchone()
    return row is not None


def insert_lead(conn: sqlite3.Connection, lead: dict[str, Any]) -> bool:
    now = utc_now()
    params = {
        "place_id": lead["place_id"],
        "name": lead["name"],
        "slug": lead["slug"],
        "category": lead.get("category"),
        "phone": lead.get("phone"),
        "email": lead.get("email"),
        "address": lead.get("address"),
        "city": lead.get("city"),
        "lat": lead.get("lat"),
        "lng": lead.get("lng"),
        "rating": lead.get("rating"),
        "review_count": lead.get("review_count"),
        "reviews_json": json_text(lead.get("reviews")),
        "photo_urls_json": json_text(lead.get("photo_urls")),
        "hours_json": json_text(lead.get("hours")),
        "has_website": int(bool(lead.get("has_website"))),
        "generated_content_json": None,
        "preview_url": None,
        "status": "scraped",
        "error": None,
        "created_at": now,
        "updated_at": now,
    }
    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO leads (
          place_id, name, slug, category, phone, email, address, city, lat, lng,
          rating, review_count, reviews_json, photo_urls_json, hours_json,
          has_website, generated_content_json, preview_url, status, error,
          created_at, updated_at
        )
        VALUES (
          :place_id, :name, :slug, :category, :phone, :email, :address, :city,
          :lat, :lng, :rating, :review_count, :reviews_json, :photo_urls_json,
          :hours_json, :has_website, :generated_content_json, :preview_url,
          :status, :error, :created_at, :updated_at
        )
        """,
        params,
    )
    return cursor.rowcount == 1


def fetch_by_status(
    conn: sqlite3.Connection, status: str, limit: int | None = None
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM leads WHERE status = ? ORDER BY id"
    params: list[Any] = [status]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    return list(conn.execute(sql, params))


def update_lead(conn: sqlite3.Connection, lead_id: int, **fields: Any) -> None:
    fields["updated_at"] = utc_now()
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values())
    values.append(lead_id)
    conn.execute(f"UPDATE leads SET {assignments} WHERE id = ?", values)


def rows_to_dicts(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]
