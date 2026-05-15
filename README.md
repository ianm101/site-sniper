# SiteSnipe

SiteSnipe is a Python 3.11+ CLI pipeline for finding local businesses without websites, generating draft static sites, deploying previews to Cloudflare Pages branches, and exporting an operator worklist CSV.

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill `.env`:

```bash
APIFY_TOKEN=
ANTHROPIC_API_KEY=
CLOUDFLARE_API_TOKEN=
CLOUDFLARE_ACCOUNT_ID=
CF_PAGES_PROJECT=sitesnipe-previews
```

Install Wrangler separately and authenticate it for the Cloudflare account used by `CLOUDFLARE_API_TOKEN`.

## Run

```bash
python -m sitesnipe scrape --category "plumber" --city "Houston, TX" --max 100
python -m sitesnipe enrich
python -m sitesnipe generate
python -m sitesnipe deploy
python -m sitesnipe export --out leads.csv
```

Each stage only processes rows in the prior status, so reruns are safe. Data is stored in `data/leads.db`. Rendered sites are written to `dist/<slug>/index.html` before deployment.

## Notes

- Default scraper actor is `compass/google-maps-extractor`, matching the MVP spec.
- If you need real review text and photo URLs from Apify, set `APIFY_ACTOR_ID=compass/crawler-google-places`; the scraper input and output normalizer support that actor too.
- Hunter enrichment is intentionally minimal. If `HUNTER_API_KEY` is absent or no candidate domain is available, rows still move to `enriched`.
- No email sending, scheduler, queue, payments, CMS, or dashboard are included.
