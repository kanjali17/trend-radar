"""Weekly hype scorecard. Free sources only.

    python -m jobs.run_scorecard
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone

import httpx

from . import scorecard
from .config import Settings
from .store import PostgresStore

log = logging.getLogger("run_scorecard")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    if not settings.db_url:
        log.error("SUPABASE_DB_URL is not set")
        return 2
    store = PostgresStore(settings.db_url)
    now = datetime.now(timezone.utc)
    run_id = store.start_job("scorecard", now)
    try:
        with httpx.Client(timeout=30, headers={"User-Agent": "trend-radar/0.1"}) as client:
            counts = scorecard.run(store.conn, client, now, settings.github_token)
    except Exception as exc:
        store.conn.rollback()
        store.finish_job(run_id, False, 0, repr(exc)[:2000])
        raise
    store.finish_job(run_id, True, counts["topics"] + counts["breakouts"], None)
    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
