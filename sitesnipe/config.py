from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    def load_dotenv(*_args: object, **_kwargs: object) -> bool:
        return False


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "leads.db"
DIST_DIR = ROOT_DIR / "dist"
TEMPLATES_DIR = ROOT_DIR / "templates"


@dataclass(frozen=True)
class Settings:
    apify_token: str | None
    anthropic_api_key: str | None
    cloudflare_api_token: str | None
    cloudflare_account_id: str | None
    cf_pages_project: str
    hunter_api_key: str | None
    apify_actor_id: str


def load_settings() -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    return Settings(
        apify_token=os.getenv("APIFY_TOKEN"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        cloudflare_api_token=os.getenv("CLOUDFLARE_API_TOKEN"),
        cloudflare_account_id=os.getenv("CLOUDFLARE_ACCOUNT_ID"),
        cf_pages_project=os.getenv("CF_PAGES_PROJECT", "sitesnipe-previews"),
        hunter_api_key=os.getenv("HUNTER_API_KEY"),
        apify_actor_id=os.getenv("APIFY_ACTOR_ID", "compass/google-maps-extractor"),
    )


def require(value: str | None, name: str) -> str:
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value
