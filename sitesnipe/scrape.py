from __future__ import annotations

import json
from typing import Any

from .config import load_settings, require
from .db import connect, init_db, insert_lead, slug_exists
from .slug import business_slug


def run(category: str, city: str, max_results: int) -> int:
    from apify_client import ApifyClient

    settings = load_settings()
    client = ApifyClient(require(settings.apify_token, "APIFY_TOKEN"))
    run_input = build_actor_input(settings.apify_actor_id, category, city, max_results)
    actor_run = client.actor(settings.apify_actor_id).call(run_input=run_input)

    inserted = 0
    skipped = 0
    conn = connect()
    init_db(conn)
    try:
        for item in client.dataset(actor_run["defaultDatasetId"]).iterate_items():
            if item_has_website(item):
                skipped += 1
                continue
            lead = normalize_item(item, category=category, fallback_city=city)
            if lead is None:
                skipped += 1
                continue
            lead["slug"] = unique_slug(conn, business_slug(lead["name"], lead.get("city") or city))
            if insert_lead(conn, lead):
                inserted += 1
            else:
                skipped += 1
        conn.commit()
    finally:
        conn.close()

    print(f"scrape complete: inserted={inserted} skipped={skipped}")
    return inserted


def build_actor_input(actor_id: str, category: str, city: str, max_results: int) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "searchStringsArray": [category],
        "locationQuery": city,
        "maxCrawledPlacesPerSearch": max_results,
        "language": "en",
        "website": "withoutWebsite",
        "skipClosedPlaces": True,
        "scrapePlaceDetailPage": True,
        "scrapeSocialMediaProfiles": {
            "facebooks": False,
            "instagrams": False,
            "youtubes": False,
            "tiktoks": False,
            "twitters": False,
        },
        "maximumLeadsEnrichmentRecords": 0,
    }
    if actor_id == "compass/crawler-google-places":
        payload.update(
            {
                "maxReviews": 5,
                "reviewsSort": "newest",
                "reviewsOrigin": "google",
                "scrapeReviewsPersonalData": False,
                "maxImages": 3,
                "scrapeImageAuthors": False,
            }
        )
    return payload


def unique_slug(conn: Any, base_slug: str) -> str:
    candidate = base_slug
    suffix = 2
    while slug_exists(conn, candidate):
        candidate = f"{base_slug}-{suffix}"
        suffix += 1
    return candidate


def normalize_item(
    item: dict[str, Any], category: str, fallback_city: str
) -> dict[str, Any] | None:
    place_id = first_value(item, "placeId", "place_id", "id")
    name = first_value(item, "title", "name", "businessName")
    if not place_id or not name:
        return None

    location = item.get("location") if isinstance(item.get("location"), dict) else {}
    categories = item.get("categories") if isinstance(item.get("categories"), list) else []
    row_category = first_value(item, "categoryName", "category") or (categories[0] if categories else category)
    city = first_value(item, "city") or fallback_city

    return {
        "place_id": str(place_id),
        "name": str(name),
        "category": row_category,
        "phone": first_value(item, "phone", "phoneUnformatted", "phoneNumber"),
        "email": extract_email(item),
        "address": first_value(item, "address", "fullAddress"),
        "city": city,
        "lat": number_value(location.get("lat") or first_value(item, "lat", "latitude")),
        "lng": number_value(location.get("lng") or first_value(item, "lng", "longitude")),
        "rating": number_value(first_value(item, "totalScore", "rating", "stars")),
        "review_count": int_value(first_value(item, "reviewsCount", "reviewCount", "user_ratings_total")),
        "reviews": normalize_reviews(item),
        "photo_urls": normalize_photo_urls(item),
        "hours": normalize_hours(item),
        "has_website": 0,
    }


def item_has_website(item: dict[str, Any]) -> bool:
    website = first_value(item, "website", "site", "urlWebsite")
    return bool(str(website).strip()) if website is not None else False


def first_value(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def number_value(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def int_value(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None


def extract_email(item: dict[str, Any]) -> str | None:
    direct = first_value(item, "email", "businessEmail")
    if direct:
        return str(direct)
    emails = item.get("emails")
    if isinstance(emails, list) and emails:
        first = emails[0]
        if isinstance(first, str):
            return first
        if isinstance(first, dict):
            return first_value(first, "email", "value")
    leads = item.get("leads")
    if isinstance(leads, list):
        for lead in leads:
            if isinstance(lead, dict) and lead.get("email"):
                return str(lead["email"])
    return None


def normalize_reviews(item: dict[str, Any]) -> list[dict[str, Any]]:
    reviews = item.get("reviews")
    if not isinstance(reviews, list):
        return []
    normalized = []
    for review in reviews[:5]:
        if not isinstance(review, dict):
            continue
        text = first_value(review, "text", "reviewText", "textTranslated", "comment")
        if not text:
            continue
        normalized.append(
            {
                "text": str(text),
                "rating": number_value(first_value(review, "stars", "rating")),
                "author": first_value(review, "name", "author", "reviewerName") or "Customer",
            }
        )
    return normalized


def normalize_photo_urls(item: dict[str, Any]) -> list[str]:
    candidates = []
    for key in ("imageUrls", "photoUrls", "photos", "images", "imageUrl"):
        value = item.get(key)
        if value:
            candidates.append(value)

    urls: list[str] = []
    for candidate in candidates:
        if isinstance(candidate, str):
            urls.append(candidate)
        elif isinstance(candidate, list):
            for entry in candidate:
                if isinstance(entry, str):
                    urls.append(entry)
                elif isinstance(entry, dict):
                    url = first_value(entry, "url", "imageUrl", "photoUrl", "thumbnailUrl")
                    if url:
                        urls.append(str(url))
        if len(urls) >= 3:
            break
    return urls[:3]


def normalize_hours(item: dict[str, Any]) -> Any:
    hours = first_value(item, "openingHours", "hours", "openingHoursText")
    if isinstance(hours, str):
        try:
            return json.loads(hours)
        except json.JSONDecodeError:
            return [{"day": "Hours", "hours": hours}]
    return hours or []
