"""Compare clustering thresholds on one fetch of live data (or a raw dump dir).

    RAW_DUMP_DIR=raw python scripts/tune_cluster.py --out tune.md
    python scripts/tune_cluster.py --raw raw --out tune.md
"""
import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs import run_trends  # noqa: E402
from jobs.config import Settings  # noqa: E402
from jobs.embed import MiniLMEmbedder  # noqa: E402
from jobs.replay import load_raw  # noqa: E402
from jobs.store import MemoryStore  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", help="replay this raw dump dir instead of fetching")
    ap.add_argument("--thresholds", default="0.55,0.6,0.65,0.7,0.75,0.8")
    ap.add_argument("--out", default="tune.md")
    ap.add_argument("--model-cache")
    args = ap.parse_args()

    if args.raw:
        items = load_raw(args.raw)
    else:
        items, status = run_trends.fetch_all(Settings())
        print(status)
        if os.environ.get("RAW_DUMP_DIR"):
            items = load_raw(os.environ["RAW_DUMP_DIR"])
    embedder = MiniLMEmbedder(cache_dir=args.model_cache)
    now = datetime.now(timezone.utc)
    run_trends.fetch_all = lambda s, only=None: (items, {"replay": f"ok ({len(items)} items)"})

    out = [f"# Threshold sweep ({len(items)} items, {now:%Y-%m-%d %H:%M} UTC)", ""]
    for th in [float(x) for x in args.thresholds.split(",")]:
        store = MemoryStore()
        run_trends.run_once(store, Settings(cluster_threshold=th), embedder, now=now)
        members = {}
        for tid, iid in store.topic_items:
            members.setdefault(tid, []).append(store.items[iid])
        vis = sorted((t for t in store.topics.values() if t.visible), key=lambda t: -t.heat_score)
        strong = [t for t in vis if {m.kind for m in members[t.id]} - {"arxiv", "hf_paper"}]
        out += [f"## threshold {th}: {len(store.topics)} topics, {len(vis)} visible, "
                f"{len(strong)} beyond arXiv+HF-paper pairs", ""]
        for t in strong:
            ms = members[t.id]
            out.append(f"- **{t.name}** (heat {t.heat_score:.0f}, {t.category}, {len(ms)} items) — "
                       + " / ".join(f"{m.kind}: {(m.title or '')[:60]}" for m in ms[:6]))
        out.append("")
    Path(args.out).write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
