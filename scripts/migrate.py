"""Apply db/migrations/*.sql in order, once each. Needs SUPABASE_DB_URL.

    python scripts/migrate.py
"""
import os
import pathlib
import sys

import psycopg

MIGRATIONS = pathlib.Path(__file__).resolve().parent.parent / "db" / "migrations"


def main() -> int:
    dsn = os.environ.get("SUPABASE_DB_URL")
    if not dsn:
        print("SUPABASE_DB_URL is not set", file=sys.stderr)
        return 2
    with psycopg.connect(dsn, autocommit=False, prepare_threshold=None) as conn:
        # One transaction holds a transaction-scoped advisory lock, so concurrent workflows
        # (trends and breakouts) queue instead of racing on schema_migrations. Works through poolers.
        with conn.transaction():
            conn.execute("select pg_advisory_xact_lock(7270001)")
            conn.execute("create table if not exists schema_migrations "
                         "(name text primary key, applied_at timestamptz default now())")
            done = {r[0] for r in conn.execute("select name from schema_migrations")}
            for path in sorted(MIGRATIONS.glob("*.sql")):
                if path.name in done:
                    continue
                print(f"applying {path.name}")
                conn.execute(path.read_text())
                conn.execute("insert into schema_migrations (name) values (%s)", (path.name,))
    print("migrations up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
