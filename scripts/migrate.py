"""Manage database migrations.

python scripts/migrate.py                 # upgrade to the latest version
python scripts/migrate.py upgrade [rev]   # upgrade to a revision (default: head)
python scripts/migrate.py downgrade rev   # go back to a revision ('base' = empty database)
python scripts/migrate.py current         # show which version the database is at
"""

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"


def main() -> int:
    sys.path.insert(0, str(BACKEND_DIR))
    from app.config import get_settings
    from app.database.database import Database, sync_database_url
    from app.database.migrations import downgrade, head_revision, upgrade
    from app.exceptions import ConfigError

    parser = argparse.ArgumentParser(description="JARVIS database migrations")
    parser.add_argument(
        "action", nargs="?", default="upgrade", choices=["upgrade", "downgrade", "current"]
    )
    parser.add_argument("revision", nargs="?", default=None)
    args = parser.parse_args()

    try:
        settings = get_settings()
    except ConfigError as exc:
        print(f"\nCannot read settings.\n{exc.message}\n")
        return 1

    url = sync_database_url(settings)
    if args.action == "upgrade":
        upgrade(url, args.revision or "head")
        print(f"Database is now at: {args.revision or head_revision()}")
    elif args.action == "downgrade":
        if not args.revision:
            print("Give a target revision, for example: python scripts/migrate.py downgrade base")
            return 1
        downgrade(url, args.revision)
        print(f"Database is now at: {args.revision}")
    else:
        import asyncio

        async def show() -> None:
            db = Database.from_settings(settings)
            try:
                current = await db.schema_version()
            finally:
                await db.dispose()
            print(
                f"Database version: {current or 'not migrated'}  (latest available: {head_revision()})"
            )

        asyncio.run(show())
    return 0


if __name__ == "__main__":
    sys.exit(main())
