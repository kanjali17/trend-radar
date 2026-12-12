"""Row level security for per-user state (db/migrations/0013_user_state.sql).

Runs only when TEST_DATABASE_URL is set (CI sets it). Acts as Supabase's `authenticated` and `anon`
roles with a JWT subject, the way PostgREST does, and checks that a reader only ever reaches their
own rows.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")
ROOT = Path(__file__).resolve().parents[2]

ALICE, BOB = uuid.uuid4(), uuid.uuid4()


@pytest.fixture
def conn():
    import psycopg

    with psycopg.connect(DSN, autocommit=True) as c:
        for role in ("anon", "authenticated"):
            c.execute(f"do $$ begin create role {role} nologin; exception when duplicate_object then null; end $$")
    env = {**os.environ, "SUPABASE_DB_URL": DSN}
    subprocess.run([sys.executable, str(ROOT / "scripts" / "migrate.py")], check=True, env=env)
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("insert into auth.users (id) values (%s), (%s)", (ALICE, BOB))
        c.execute(
            "insert into user_state (user_id, key, value) values (%s, 'tr.interests', '[\"python\"]'), "
            "(%s, 'tr.interests', '[\"robotics\"]')",
            (ALICE, BOB),
        )
        yield c
        c.execute("delete from auth.users where id in (%s, %s)", (ALICE, BOB))


def as_user(c, role, sub=None):
    c.execute("reset role")
    c.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(sub) if sub else "",))
    c.execute(f"set role {role}")


def test_reader_sees_only_own_rows(conn):
    as_user(conn, "authenticated", ALICE)
    rows = conn.execute("select user_id, value from user_state").fetchall()
    conn.execute("reset role")
    assert rows == [(ALICE, ["python"])]


def test_reader_cannot_write_for_someone_else(conn):
    import psycopg

    as_user(conn, "authenticated", ALICE)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("insert into user_state (user_id, key, value) values (%s, 'tr.follows', '[]')", (BOB,))
    # An update aimed at another reader's row matches nothing.
    assert conn.execute("update user_state set value = '[]' where user_id = %s", (BOB,)).rowcount == 0
    assert conn.execute("delete from user_state where user_id = %s", (BOB,)).rowcount == 0
    conn.execute("reset role")
    assert conn.execute("select value from user_state where user_id = %s", (BOB,)).fetchone() == (["robotics"],)


def test_reader_can_upsert_own_rows(conn):
    as_user(conn, "authenticated", ALICE)
    conn.execute(
        "insert into user_state (user_id, key, value) values (%s, 'tr.interests', '[\"infra\"]') "
        "on conflict (user_id, key) do update set value = excluded.value",
        (ALICE,),
    )
    conn.execute("reset role")
    assert conn.execute("select value from user_state where user_id = %s", (ALICE,)).fetchone() == (["infra"],)


def test_anonymous_visitor_has_no_access(conn):
    import psycopg

    as_user(conn, "anon")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("select * from user_state")
    conn.execute("reset role")


def test_keys_outside_the_app_namespace_are_rejected(conn):
    import psycopg

    as_user(conn, "authenticated", ALICE)
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("insert into user_state (user_id, key, value) values (%s, 'other', '1')", (ALICE,))
    conn.execute("reset role")


def test_deleting_the_account_deletes_its_state(conn):
    conn.execute("delete from auth.users where id = %s", (BOB,))
    assert conn.execute("select count(*) from user_state where user_id = %s", (BOB,)).fetchone() == (0,)
