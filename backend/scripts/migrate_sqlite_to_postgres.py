"""Migrate all data from local SQLite (garmin_coach.db) into cloud PostgreSQL.

Usage:
    uv run python scripts/migrate_sqlite_to_postgres.py --target "postgresql://..."
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, normalize_database_url  # noqa: E402
from app import models  # noqa: F401, E402


def migrate(source_url: str, target_url: str, wipe_target: bool = False) -> None:
    src_engine = create_engine(source_url, connect_args={"check_same_thread": False}, future=True)
    dst_url = normalize_database_url(target_url)
    dst_engine = create_engine(dst_url, pool_pre_ping=True, future=True)

    Base.metadata.create_all(bind=dst_engine)

    tables = list(Base.metadata.sorted_tables)
    with Session(src_engine) as src_db, Session(dst_engine) as dst_db:
        if wipe_target:
            for table in reversed(tables):
                dst_db.execute(table.delete())
            dst_db.commit()

        for table in tables:
            existing_count = dst_db.execute(text(f"SELECT COUNT(*) FROM {table.name}")).scalar_one()
            rows = src_db.execute(table.select()).mappings().all()
            if not rows:
                print(f"[skip] {table.name}: 0 rows in source")
                continue
            if existing_count > 0 and not wipe_target:
                print(f"[skip] {table.name}: target already has {existing_count} rows (use --wipe to replace)")
                continue

            dst_db.execute(table.insert(), [dict(r) for r in rows])
            dst_db.commit()
            print(f"[ok]   {table.name}: copied {len(rows)} rows")

            if "id" in table.c and dst_engine.dialect.name == "postgresql":
                dst_db.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), true)"
                    )
                )
                dst_db.commit()

    print("Migration complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate SQLite garmin_coach.db to PostgreSQL.")
    parser.add_argument(
        "--source",
        default=f"sqlite:///{(BACKEND_DIR / 'garmin_coach.db').as_posix()}",
        help="Source SQLite URL",
    )
    parser.add_argument(
        "--target",
        default=os.getenv("TARGET_DATABASE_URL") or os.getenv("DATABASE_URL", ""),
        help="Target PostgreSQL URL (postgresql://...)",
    )
    parser.add_argument(
        "--wipe",
        action="store_true",
        help="Delete existing rows in target tables before inserting.",
    )
    args = parser.parse_args()
    if not args.target or args.target.startswith("sqlite"):
        raise SystemExit("Error: pass --target with a PostgreSQL URL (postgresql://...).")
    migrate(args.source, args.target, wipe_target=args.wipe)


if __name__ == "__main__":
    main()
