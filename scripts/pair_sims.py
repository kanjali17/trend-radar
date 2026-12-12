"""Temporary diagnostic: cosine similarity between items on the same golden-set story."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
from jobs import run_trends
from jobs.config import Settings
from jobs.embed import MiniLMEmbedder

STORIES = {
    "trace": r"TRACE Act|open-weight AI with KYC",
    "huang": r"Huang",
    "hashi": r"HashiCorp",
    "managed": r"Managed Agents",
    "deepseek": r"DeepSeek",
}
items, status = run_trends.fetch_all(Settings())
e = MiniLMEmbedder(cache_dir=str(Path.home() / ".cache/fastembed"))
out = ["# Pair sims", ""]
for name, pat in STORIES.items():
    sel = [i for i in items if re.search(pat, i.title or "", re.I)]
    if len(sel) < 2:
        out.append(f"## {name}: {len(sel)} items"); continue
    v = e.embed([i.embed_text() for i in sel]); v = v / np.linalg.norm(v, axis=1, keepdims=True)
    s = v @ v.T
    out.append(f"## {name}")
    for a in range(len(sel)):
        out.append(f"- [{a}] {sel[a].source} | {sel[a].title[:90]}")
    for a in range(len(sel)):
        out.append("    " + " ".join(f"{s[a,b]:.2f}" for b in range(len(sel))))
Path("tune.md").write_text("\n".join(out))
