from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import DIST_DIR, TEMPLATES_DIR, load_settings, require
from .db import connect, fetch_by_status, init_db, update_lead


def run(limit: int | None = None) -> int:
    settings = load_settings()
    require(settings.cloudflare_api_token, "CLOUDFLARE_API_TOKEN")
    require(settings.cloudflare_account_id, "CLOUDFLARE_ACCOUNT_ID")
    if shutil.which("wrangler") is None:
        raise RuntimeError("Wrangler CLI not found. Install it before running deploy.")

    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("site.html.j2")
    conn = connect()
    init_db(conn)
    deployed = 0
    failed = 0
    try:
        rows = fetch_by_status(conn, "generated", limit=limit)
        for row in rows:
            try:
                render_site(template, dict(row))
                preview_url = deploy_site(row["slug"], settings.cf_pages_project)
            except Exception as exc:
                update_lead(conn, row["id"], status="failed", error=str(exc))
                failed += 1
                continue
            update_lead(conn, row["id"], preview_url=preview_url, status="deployed", error=None)
            deployed += 1
        conn.commit()
    finally:
        conn.close()

    print(f"deploy complete: deployed={deployed} failed={failed}")
    return deployed


def render_site(template: Any, row: dict[str, Any]) -> Path:
    content = json.loads(row["generated_content_json"])
    photo_urls = json_loads(row.get("photo_urls_json"), [])
    hours = normalize_hours(json_loads(row.get("hours_json"), []))
    output_dir = DIST_DIR / row["slug"]
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "index.html"
    html = template.render(
        name=row["name"],
        category=row["category"],
        phone=row["phone"],
        email=row["email"],
        address=row["address"],
        city=row["city"],
        lat=row["lat"],
        lng=row["lng"],
        rating=row["rating"],
        review_count=row["review_count"],
        content=content,
        photo_urls=photo_urls,
        hours=hours,
    )
    output_path.write_text(html, encoding="utf-8")
    return output_path


def deploy_site(slug: str, project: str) -> str:
    target = DIST_DIR / slug
    env = os.environ.copy()
    result = subprocess.run(
        [
            "wrangler",
            "pages",
            "deploy",
            str(target),
            f"--project-name={project}",
            f"--branch={slug}",
        ],
        check=False,
        text=True,
        capture_output=True,
        env=env,
    )
    output = f"{result.stdout}\n{result.stderr}"
    if result.returncode != 0:
        raise RuntimeError(output.strip() or f"wrangler failed with exit code {result.returncode}")
    return parse_pages_url(output) or f"https://{slug}.{project}.pages.dev"


def parse_pages_url(output: str) -> str | None:
    matches = re.findall(r"https://[^\s)]+?\.pages\.dev[^\s)]*", output)
    if not matches:
        return None
    return matches[-1].rstrip(".,")


def json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def normalize_hours(value: Any) -> list[dict[str, str]]:
    if isinstance(value, list):
        normalized = []
        for item in value:
            if isinstance(item, dict):
                day = str(item.get("day") or item.get("name") or "Hours")
                hours = str(item.get("hours") or item.get("value") or item.get("text") or "")
                if hours:
                    normalized.append({"day": day, "hours": hours})
            elif isinstance(item, str):
                normalized.append({"day": "Hours", "hours": item})
        return normalized
    if isinstance(value, dict):
        return [{"day": str(day), "hours": str(hours)} for day, hours in value.items()]
    if isinstance(value, str):
        return [{"day": "Hours", "hours": value}]
    return []
