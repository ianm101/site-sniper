from __future__ import annotations

import re
import unicodedata


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_value.lower()).strip("-")
    return re.sub(r"-{2,}", "-", slug) or "site"


def business_slug(name: str, city: str | None) -> str:
    parts = [slugify(name)]
    if city:
        parts.append(slugify(city))
    return "-".join(parts)
