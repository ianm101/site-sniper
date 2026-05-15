from __future__ import annotations

import csv
from pathlib import Path

from .db import connect, init_db


FIELDS = ["name", "category", "city", "phone", "email", "preview_url", "rating", "review_count"]


def run(out: str) -> int:
    output_path = Path(out)
    if output_path.parent != Path("."):
        output_path.parent.mkdir(parents=True, exist_ok=True)

    conn = connect()
    init_db(conn)
    try:
        rows = conn.execute(
            """
            SELECT name, category, city, phone, email, preview_url, rating, review_count
            FROM leads
            WHERE status = 'deployed'
              AND preview_url IS NOT NULL
              AND (
                (email IS NOT NULL AND TRIM(email) != '')
                OR (phone IS NOT NULL AND TRIM(phone) != '')
              )
            ORDER BY id
            """
        ).fetchall()
    finally:
        conn.close()

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row[field] for field in FIELDS})

    print(f"export complete: rows={len(rows)} out={output_path}")
    return len(rows)
