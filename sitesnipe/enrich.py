from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from .config import load_settings
from .db import connect, fetch_by_status, init_db, update_lead


def run(limit: int | None = None) -> int:
    settings = load_settings()
    conn = connect()
    init_db(conn)
    updated = 0
    try:
        rows = fetch_by_status(conn, "scraped", limit=limit)
        for row in rows:
            email = row["email"]
            if row["phone"] and not email and settings.hunter_api_key:
                domain = extract_candidate_domain(dict(row))
                if domain:
                    email = hunter_lookup(domain, settings.hunter_api_key)
            update_lead(conn, row["id"], email=email, status="enriched", error=None)
            updated += 1
        conn.commit()
    finally:
        conn.close()

    print(f"enrich complete: updated={updated}")
    return updated


def extract_candidate_domain(row: dict[str, Any]) -> str | None:
    for key in ("reviews_json", "photo_urls_json", "hours_json"):
        value = row.get(key)
        if not value:
            continue
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            decoded = value
        domain = find_non_facebook_domain(decoded)
        if domain:
            return domain
    return None


def find_non_facebook_domain(value: Any) -> str | None:
    if isinstance(value, str):
        if "facebook.com" not in value.lower():
            return None
        parsed = urllib.parse.urlparse(value)
        hostname = parsed.hostname or ""
        if hostname and hostname not in {"facebook.com", "www.facebook.com", "m.facebook.com"}:
            return hostname.removeprefix("www.")
        return None
    if isinstance(value, list):
        for item in value:
            domain = find_non_facebook_domain(item)
            if domain:
                return domain
    if isinstance(value, dict):
        for item in value.values():
            domain = find_non_facebook_domain(item)
            if domain:
                return domain
    return None


def hunter_lookup(domain: str, api_key: str) -> str | None:
    query = urllib.parse.urlencode({"domain": domain, "api_key": api_key})
    request = urllib.request.Request(f"https://api.hunter.io/v2/domain-search?{query}")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    emails = payload.get("data", {}).get("emails", [])
    if not isinstance(emails, list):
        return None
    for email in emails:
        if isinstance(email, dict) and email.get("value"):
            return str(email["value"])
    return None
