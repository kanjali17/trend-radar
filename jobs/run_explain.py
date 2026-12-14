"""Explainers for the top trends (runs after each trends job). Needs XAI_API_KEY.

    python -m jobs.run_explain
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from .budget import Budget, month_start, monthly_budget, open_ledger
from .config import Settings
from .store import PostgresStore
from .llm import pick_llm

log = logging.getLogger("run_explain")
# The trends job runs every 10 minutes; explainers run at most this often, so a topic whose
# generation keeps failing is retried hourly instead of 144 times a day.
EVERY = timedelta(minutes=int(os.environ.get("EXPLAIN_EVERY_MINUTES", "55")))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings()
    xai = pick_llm()
    if not xai.enabled:
        log.warning("No LLM key (GEMINI_API_KEY or XAI_API_KEY) set; skipping explainers")
        return 0
    if not settings.db_url:
        log.error("SUPABASE_DB_URL is not set")
        return 2
    store = PostgresStore(settings.db_url)
    now = datetime.now(timezone.utc)
    if store.started_within("explain", now, EVERY):
        print(json.dumps({"explain": "not due"}))
        return 0
    run_id = store.start_job("explain", now)
    budget = Budget(store.month_to_date_cost(month_start(now)), monthly_budget(),
                    run_cap=float(os.environ.get("EXPLAIN_RUN_CAP_USD", "2.0")), ledger=open_ledger(run_id, now))
    from . import explain

    try:
        result = explain.run(store.conn, xai, budget, settings.github_token, now)
    except Exception as exc:
        store.finish_job(run_id, False, 0, repr(exc)[:2000], budget.spent)
        raise
    unavailable = bool(result["failed"]) and all(explain.llm_unavailable(f) for f in result["failed"])
    if unavailable:
        log.warning("LLM rate-limited or down; explainers will be retried next run")
    ok = bool(result["explained"]) or not result["failed"] or unavailable
    store.finish_job(run_id, ok, len(result["explained"]), "; ".join(result["failed"]) or None, budget.spent)
    print(json.dumps(result, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
