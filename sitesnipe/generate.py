from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .config import load_settings, require
from .db import connect, fetch_by_status, init_db, update_lead


SYSTEM_PROMPT = """You are writing copy for a small local business's website. You will be given the business name, category, location, real customer reviews, and hours. Write copy that sounds like a real local business owner wrote it — specific, plain, no marketing buzzwords, no "leverage" or "solutions" or "best-in-class." Weave in concrete details from the reviews (names of staff, specific services praised, response times) when present. Return only valid JSON matching the schema. No preamble, no markdown."""


class ReviewPullquote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote: str = Field(min_length=1, max_length=220)
    author: str = Field(min_length=1, max_length=80)


class GeneratedContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hero_headline: str = Field(min_length=1, max_length=60)
    hero_subhead: str = Field(min_length=1, max_length=140)
    services: list[str]
    about_paragraph: str
    cta_primary: str = Field(min_length=1, max_length=80)
    review_pullquotes: list[ReviewPullquote]

    @field_validator("services")
    @classmethod
    def validate_services(cls, value: list[str]) -> list[str]:
        if not 4 <= len(value) <= 8:
            raise ValueError("services must contain 4-8 items")
        for service in value:
            if not isinstance(service, str) or not 2 <= len(service) <= 80:
                raise ValueError("each service must be a short string")
        return value

    @field_validator("about_paragraph")
    @classmethod
    def validate_about(cls, value: str) -> str:
        words = [word for word in value.split() if word.strip()]
        if not 60 <= len(words) <= 120:
            raise ValueError("about_paragraph must be 60-120 words")
        return value

    @field_validator("review_pullquotes")
    @classmethod
    def validate_quotes(cls, value: list[ReviewPullquote]) -> list[ReviewPullquote]:
        if not 2 <= len(value) <= 3:
            raise ValueError("review_pullquotes must contain 2-3 items")
        return value


def run(limit: int | None = None) -> int:
    from anthropic import Anthropic

    settings = load_settings()
    client = Anthropic(api_key=require(settings.anthropic_api_key, "ANTHROPIC_API_KEY"))
    conn = connect()
    init_db(conn)
    completed = 0
    failed = 0
    try:
        rows = fetch_by_status(conn, "enriched", limit=limit)
        for row in rows:
            try:
                content = generate_for_row(client, dict(row))
            except Exception as exc:
                update_lead(conn, row["id"], status="failed", error=str(exc))
                failed += 1
                continue
            update_lead(
                conn,
                row["id"],
                generated_content_json=content.model_dump_json(),
                status="generated",
                error=None,
            )
            completed += 1
        conn.commit()
    finally:
        conn.close()

    print(f"generate complete: generated={completed} failed={failed}")
    return completed


def generate_for_row(client: Any, row: dict[str, Any]) -> GeneratedContent:
    validation_error: Exception | None = None
    for attempt in range(2):
        text = call_claude(client, build_prompt(row, validation_error if attempt else None))
        try:
            return GeneratedContent.model_validate_json(extract_json_object(text))
        except (ValidationError, ValueError) as exc:
            validation_error = exc
    raise RuntimeError(f"Claude returned invalid JSON after retry: {validation_error}")


def call_claude(client: Any, prompt: str) -> str:
    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=1200,
        temperature=0.3,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    parts = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "".join(parts).strip()


def build_prompt(row: dict[str, Any], validation_error: Exception | None = None) -> str:
    reviews = json_loads(row.get("reviews_json"), [])
    hours = json_loads(row.get("hours_json"), [])
    photos = json_loads(row.get("photo_urls_json"), [])
    payload = {
        "business": {
            "name": row.get("name"),
            "category": row.get("category"),
            "city": row.get("city"),
            "address": row.get("address"),
            "phone": row.get("phone"),
            "rating": row.get("rating"),
            "review_count": row.get("review_count"),
        },
        "recent_reviews": reviews[:5] if isinstance(reviews, list) else [],
        "hours": hours,
        "photo_urls": photos[:3] if isinstance(photos, list) else [],
    }
    retry_note = ""
    if validation_error:
        retry_note = f"\nPrevious response failed validation: {validation_error}\nReturn corrected JSON only."
    return f"""
Return strict JSON with exactly these keys:
{{
  "hero_headline": "string, max 60 chars",
  "hero_subhead": "string, max 140 chars",
  "services": ["4-8 short service strings"],
  "about_paragraph": "60-120 words, specific and plain",
  "cta_primary": "short CTA, use the phone number when present",
  "review_pullquotes": [
    {{"quote": "lightly edited real review quote", "author": "review author or Customer"}}
  ]
}}

Rules:
- Use only facts present in the input.
- If reviews are missing, do not invent customer quotes; write conservative generic pullquotes from available rating context.
- Avoid em dashes and inflated phrases like "premier destination."
- Keep service names practical for the category.

Input:
{json.dumps(payload, ensure_ascii=False, indent=2)}
{retry_note}
""".strip()


def json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def extract_json_object(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found")
    return stripped[start : end + 1]
