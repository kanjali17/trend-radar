"""Trends job (every 10 minutes): ingest -> embed -> cluster -> score -> snapshot.

    python -m jobs.run_trends                 # live: writes to Supabase (SUPABASE_DB_URL)
    python -m jobs.run_trends --dry-run       # in-memory store, prints the topic table
    python -m jobs.run_trends --dry-run --runs 2 --report out.md   # also checks re-run idempotency
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import traceback
from datetime import datetime, timezone

from . import llm_naming
from .budget import Budget, month_start, monthly_budget, open_ledger
from .config import Settings
from .embed import MiniLMEmbedder
from .fetchers import FETCHERS
from .llm import pick_llm
from .models import Item
from .pipeline import compute
from .store import MemoryStore, PostgresStore, Store

log = logging.getLogger("run_trends")


def fetch_all(settings: Settings, only: list[str] | None = None) -> tuple[list[Item], dict[str, str]]:
    items: list[Item] = []
    status: dict[str, str] = {}
    for name, fetch in FETCHERS.items():
        if only and name not in only:
            continue
        try:
            batch = fetch(settings)
            items.extend(batch)
            status[name] = f"ok ({len(batch)} items)"
        except Exception as exc:  # one broken source must not stop the run
            log.exception("fetcher %s failed", name)
            status[name] = f"FAILED: {type(exc).__name__}: {exc}"[:300]
    return items, status


def name_topics(store: Store, llm, now: datetime, run_id: int | None = None) -> tuple[dict, float]:
    """LLM naming post-pass. Best effort: any failure leaves the rule-based names in place."""
    budget = Budget(store.month_to_date_cost(month_start(now)), monthly_budget(),
                    run_cap=float(os.environ.get("NAMING_RUN_CAP_USD", "0.25")),
                    ledger=open_ledger(run_id, now) if isinstance(store, PostgresStore) else None)
    try:
        return llm_naming.run(store, llm, budget, now), budget.spent
    except Exception:
        log.exception("LLM naming failed; keeping rule-based names")
        return {"error": True}, budget.spent


def run_once(store: Store, settings: Settings, embedder, now: datetime | None = None,
             only: list[str] | None = None, llm=None) -> dict:
    """`llm` is the naming client (None = rule-based names only; tests never pass one)."""
    now = now or datetime.now(timezone.utc)
    run_id = store.start_job("trends", now)
    fetched = 0
    try:
        items, status = fetch_all(settings, only)
        fetched = len(items)
        if not items:
            raise RuntimeError(f"every fetcher failed: {status}")
        store.upsert_items(items, now)
        state = store.load_state(now, settings.window_days)
        changes = compute(state, embedder, settings.cluster_threshold, now)
        if changes.embeddings:
            store.save_embeddings(changes.embeddings)
        store.apply(changes)
        naming, cost = name_topics(store, llm, now, run_id)
        try:
            ranked = store.rank_importance(now)
        except Exception:
            log.exception("importance ranking failed; keeping the previous scores")
            ranked = {"error": True}
        failed = [k for k, v in status.items() if v.startswith("FAILED")]
        store.finish_job(run_id, True, fetched, "; ".join(f"{k}: {status[k]}" for k in failed) or None,
                         cost_usd=cost)
        return {"status": status, "new_topics": len(changes.new_topics),
                "updated_topics": len(changes.topic_updates), "fetched": fetched, "naming": naming,
                "importance": ranked}
    except Exception:
        store.finish_job(run_id, False, fetched, traceback.format_exc()[-2000:])
        raise


def report_memory(store: MemoryStore, runs: list[dict]) -> str:
    topics = list(store.topics.values())
    visible = sorted((t for t in topics if t.visible and not t.hidden), key=lambda t: -t.heat_score)
    slugs = [t.slug for t in topics]
    pairs = list(store.topic_items)
    lines = ["# Trend Radar Phase 1 dry run", ""]
    for i, r in enumerate(runs, 1):
        lines.append(f"**Run {i}:** fetched {r['fetched']} items, {r['new_topics']} new topics, "
                     f"{r['updated_topics']} updated")
        for src, s in r["status"].items():
            lines.append(f"- {src}: {s}")
        lines.append("")
    items_by_key = len(store.by_key)
    lines += [
        "## Checks",
        f"- Items stored: {len(store.items)} (unique source+id keys: {items_by_key})",
        f"- Topics: {len(topics)} total, **{len(visible)} visible** ({sum(t.source_count < 2 for t in visible)} on one official lab post)",
        f"- Duplicate slugs: {len(slugs) - len(set(slugs))}",
        f"- Items in more than one topic: {len(pairs) - len({iid for _, iid in pairs})}",
        "",
        "## Visible topics (two sources, or a lab's official post), by heat",
        "",
        "| # | Heat | Status | Category | Sources | Name | One-liner | Items |",
        "|---|---|---|---|---|---|---|---|",
    ]
    members: dict[int, list[Item]] = {}
    for tid, iid in pairs:
        members.setdefault(tid, []).append(store.items[iid])
    for n, t in enumerate(visible, 1):
        ms = members.get(t.id, [])
        srcs = ",".join(sorted({m.source for m in ms}))
        sample = "<br>".join(f"{m.source}: {(m.title or '')[:70]}" for m in ms[:5])
        lines.append(f"| {n} | {t.heat_score:.0f} | {t.status} | {t.category} | {srcs} | {t.name} | "
                     f"{(t.one_liner or '')[:90]} | {sample} |")
    return "\n".join(lines).replace("\\", "/")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="use an in-memory store")
    parser.add_argument("--runs", type=int, default=1, help="repeat to check idempotency")
    parser.add_argument("--report", help="write a markdown report here (dry run)")
    parser.add_argument("--only", nargs="*", help="limit to these fetchers")
    parser.add_argument("--model-cache", default=None)
    parser.add_argument("--llm", action="store_true", help="dry run: also name topics with the LLM")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    settings = Settings()
    embedder = MiniLMEmbedder(cache_dir=args.model_cache)
    # A dry run is a check of fetching and clustering; it keeps rule-based names so it never
    # spends the free LLM quota the live jobs need.
    llm = pick_llm() if (not args.dry_run or args.llm) else None
    if llm is not None and not llm.enabled:
        log.info("No LLM key (GEMINI_API_KEY); topics keep their rule-based names")
        llm = None
    if args.dry_run:
        store: Store = MemoryStore()
    else:
        if not settings.db_url:
            log.error("SUPABASE_DB_URL is not set. Use --dry-run or add the secret.")
            return 2
        store = PostgresStore(settings.db_url)

    results = []
    for _ in range(args.runs):
        results.append(run_once(store, settings, embedder, only=args.only, llm=llm))
        log.info("run result: %s", results[-1])

    if isinstance(store, MemoryStore):
        report = report_memory(store, results)
        print(report)
        if args.report:
            with open(args.report, "w") as fh:
                fh.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
