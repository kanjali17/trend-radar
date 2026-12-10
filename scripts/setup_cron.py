"""Install the pg_cron schedules that dispatch the GitHub workflows, store the dispatch token in
Supabase Vault, and check one dispatch end to end. Needs SUPABASE_DB_URL and GH_DISPATCH_TOKEN.

    python scripts/setup_cron.py [--test]
"""
import os
import pathlib
import sys
import time

import psycopg

SQL = pathlib.Path(__file__).resolve().parent / "setup_cron.sql"
SECRET = "github_dispatch_token"


def store_token(conn, token: str) -> None:
    row = conn.execute("select id from vault.secrets where name = %s", (SECRET,)).fetchone()
    if row:
        conn.execute("select vault.update_secret(%s, %s)", (row[0], token))
    else:
        conn.execute("select vault.create_secret(%s, %s)", (token, SECRET))


def test_dispatch(conn) -> bool:
    req = conn.execute("select private.dispatch_workflow('scorecard.yml')").fetchone()[0]
    conn.commit()
    for _ in range(20):
        time.sleep(1)
        row = conn.execute("select status_code, error_msg from net._http_response where id = %s", (req,)).fetchone()
        if row:
            print(f"test dispatch of scorecard.yml: HTTP {row[0]} {row[1] or ''}".strip())
            return row[0] == 204
    print("test dispatch: no response after 20s")
    return False


def main() -> int:
    dsn, token = os.environ.get("SUPABASE_DB_URL"), os.environ.get("GH_DISPATCH_TOKEN")
    if not dsn or not token:
        print("SUPABASE_DB_URL and GH_DISPATCH_TOKEN are required", file=sys.stderr)
        return 2
    with psycopg.connect(dsn, prepare_threshold=None) as conn:
        conn.execute(SQL.read_text())
        store_token(conn, token)
        conn.commit()
        for name, schedule, active in conn.execute(
                "select jobname, schedule, active from cron.job where jobname like '%-dispatch' order by jobname"):
            print(f"{name:20} {schedule:15} {'active' if active else 'INACTIVE'}")
        if "--test" in sys.argv and not test_dispatch(conn):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
