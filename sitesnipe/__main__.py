from __future__ import annotations

import argparse
import sys

from .db import connect, init_db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sitesnipe")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scrape_parser = subparsers.add_parser("scrape")
    scrape_parser.add_argument("--category", default="plumber")
    scrape_parser.add_argument("--city", default="Houston, TX")
    scrape_parser.add_argument("--max", type=int, default=200, dest="max_results")

    enrich_parser = subparsers.add_parser("enrich")
    enrich_parser.add_argument("--limit", type=int)

    generate_parser = subparsers.add_parser("generate")
    generate_parser.add_argument("--limit", type=int)

    deploy_parser = subparsers.add_parser("deploy")
    deploy_parser.add_argument("--limit", type=int)

    export_parser = subparsers.add_parser("export")
    export_parser.add_argument("--out", default="leads.csv")

    args = parser.parse_args(argv)
    ensure_db()

    try:
        if args.command == "scrape":
            from . import scrape

            scrape.run(args.category, args.city, args.max_results)
        elif args.command == "enrich":
            from . import enrich

            enrich.run(args.limit)
        elif args.command == "generate":
            from . import generate

            generate.run(args.limit)
        elif args.command == "deploy":
            from . import deploy

            deploy.run(args.limit)
        elif args.command == "export":
            from . import export

            export.run(args.out)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def ensure_db() -> None:
    conn = connect()
    try:
        init_db(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
