"""Creator feeds job: posts from big tech creators on X -> items (jobs/creators.py).

    python -m jobs.run_creators
Runs before every trends run (.github/workflows/trends.yml) and does nothing unless a scheduled
hour (X_CREATOR_HOURS, UTC, default 1,9,17) has passed since its last successful run, so the
every-3-hours cron buys at most one search per listed hour. X_CREATORS=0 turns it off.
Needs X_API_BEARER_TOKEN; without it the job exits quietly.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from . import creators
from .budget import Budget, month_start, monthly_budget, open_ledger
from .config import Settings
from .fetchers import x_search
from .run_signal import cached_authors, save_authors
from .store import PostgresStore

log = logging.getLogger("run_creators")
JOB = "x_creators"
# A failed paid run is retried no sooner than this, as it was when trends ran every 3 hours.
RETRY_AFTER = timedelta(hours=3)


def last_ok_run(conn) -> datetime | None:
    with conn.cursor() as cur:
        cur.execute("select max(started_at) from job_runs where job = %s and ok", (JOB,))
        return cur.fetchone()[0]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    bearer = os.environ.get("X_API_BEARER_TOKEN", "")
    if not settings.db_url or not bearer or os.environ.get("X_CREATORS", "1") in ("0", "off"):
        print(json.dumps({"creators": "off"}))
        return 0
    store = PostgresStore(settings.db_url)
    now = datetime.now(timezone.utc)
    hours = creators.run_hours()
    slot = creators.due_slot(now, last_ok_run(store.conn), hours)
    store.conn.commit()
    if slot is not None and store.started_within(JOB, now, RETRY_AFTER):
        slot = None   # a run in this window already tried (and failed); don't pay again every 10 minutes
    if slot is None:
        print(json.dumps({"creators": "not due"}))
        return 0
    gs = creators.groups()
    group = gs[creators.group_for(now, slot, len(gs), len(hours))]
    run_id = store.start_job(JOB, now)
    budget = Budget(store.month_to_date_cost(month_start(now)), monthly_budget(),
                    run_cap=creators.worst_case(creators.posts_per_run()), ledger=open_ledger(run_id, now))
    try:
        items = creators.fetch(x_search.XSearch(bearer), budget, now, group, cached_authors, save_authors, store.conn,
                               since=creators.window(len(gs), len(hours)))
        stored = store.upsert_items(items, now)
    except Exception as exc:
        store.finish_job(run_id, False, 0, repr(exc)[:2000], budget.spent)
        raise
    store.finish_job(run_id, True, stored, None, budget.spent)
    print(json.dumps({"creators": "ran", "group": group[0], "stored": stored, "cost_usd": round(budget.spent, 4)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
