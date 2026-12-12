"""Creator feeds: posts from big tech builders, founders and reporters on X become Radar items.

Official X API v2 recent search only (`from:` a fixed list), never scraping. Stored as items with
source "x", so they cluster with the HN threads, press and company posts they discuss and count as
one source family ("x"): a creator post plus HN or press makes a topic visible, but creator posts
alone (one or many) never do. They are discussion, never evidence for a verdict (jobs/explain.py).

Cost: one search a run over one group of accounts, rotating through the groups, at most
X_CREATOR_POSTS posts each ($0.005 a post), plus a profile read per new author, cached 30 days.
Default: 3 runs a day x 10 posts = $0.15 a day, about $5 a month.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timedelta

from .budget import Budget
from .fetchers import x_search
from .models import Item
from .voices import Author

log = logging.getLogger("creators")

# handle (as on X) -> who they are. Builders, founders and researchers first, then reporters who
# break tech news. Add an account only if it posts about tech most days; the follower check in
# `trusted` drops any handle that turns out to be a small or wrong account.
CREATORS: dict[str, str] = {
    # Builders and researchers
    "karpathy": "Andrej Karpathy, AI researcher",
    "simonw": "Simon Willison, developer and LLM tools",
    "swyx": "swyx, AI engineering (Latent Space)",
    "DrJimFan": "Jim Fan, NVIDIA research",
    "emollick": "Ethan Mollick, Wharton, AI adoption",
    "jeremyphoward": "Jeremy Howard, fast.ai and Answer.AI",
    "fchollet": "François Chollet, Keras and ARC",
    "ylecun": "Yann LeCun, AI researcher",
    "AndrewYNg": "Andrew Ng, DeepLearning.AI",
    "JeffDean": "Jeff Dean, Google",
    "hardmaru": "David Ha, Sakana AI",
    "Thom_Wolf": "Thomas Wolf, Hugging Face",
    "ClementDelangue": "Clem Delangue, Hugging Face CEO",
    "_akhaliq": "AK, daily AI papers",
    "natolambert": "Nathan Lambert, AI2 (Interconnects)",
    "rasbt": "Sebastian Raschka, LLM research",
    "lilianweng": "Lilian Weng, AI researcher",
    "polynoamial": "Noam Brown, reasoning research",
    "ggerganov": "Georgi Gerganov, llama.cpp",
    "mitchellh": "Mitchell Hashimoto, developer tools",
    "rauchg": "Guillermo Rauch, Vercel CEO",
    "amasad": "Amjad Masad, Replit CEO",
    "OfficialLoganK": "Logan Kilpatrick, Google AI Studio",
    "alexalbert__": "Alex Albert, Anthropic",
    "random_walker": "Arvind Narayanan, Princeton",
    "GaryMarcus": "Gary Marcus, AI skeptic",
    # Founders and executives
    "sama": "Sam Altman, OpenAI CEO",
    "gdb": "Greg Brockman, OpenAI",
    "demishassabis": "Demis Hassabis, Google DeepMind CEO",
    "sundarpichai": "Sundar Pichai, Google CEO",
    "satyanadella": "Satya Nadella, Microsoft CEO",
    "mustafasuleyman": "Mustafa Suleyman, Microsoft AI",
    "AravSrinivas": "Aravind Srinivas, Perplexity CEO",
    "aidangomez": "Aidan Gomez, Cohere CEO",
    "levie": "Aaron Levie, Box CEO",
    "jackclarkSF": "Jack Clark, Anthropic",
    "paulg": "Paul Graham, Y Combinator",
    "patrickc": "Patrick Collison, Stripe CEO",
    # Reporters and analysts
    "karaswisher": "Kara Swisher, tech journalist",
    "caseynewton": "Casey Newton, Platformer",
    "kevinroose": "Kevin Roose, New York Times",
    "alexeheath": "Alex Heath, tech reporter",
    "markgurman": "Mark Gurman, Bloomberg (Apple)",
    "tomwarren": "Tom Warren, The Verge (Microsoft)",
    "ZoeSchiffer": "Zoë Schiffer, Wired",
    "benthompson": "Ben Thompson, Stratechery",
    "steph_palazzolo": "Stephanie Palazzolo, The Information",
    "rowancheung": "Rowan Cheung, The Rundown AI",
}
CREATOR_BY_HANDLE = {h.lower(): h for h in CREATORS}
MIN_FOLLOWERS = 20_000          # every listed account has far more; a wrong or squatted handle won't
DEFAULT_HOURS = "1,9,17"        # UTC; one group per run, in order


def posts_per_run() -> int:
    """X_CREATOR_POSTS, clamped to what one search can return (10..100)."""
    try:
        n = int(os.environ.get("X_CREATOR_POSTS", "10"))
    except ValueError:
        n = 10
    return max(10, min(100, n))


def run_hours() -> list[int]:
    hs = os.environ.get("X_CREATOR_HOURS", DEFAULT_HOURS)
    return sorted({int(h) for h in hs.split(",") if h.strip().isdigit() and int(h) < 24})


def groups() -> list[tuple[str, ...]]:
    """Split the list into as few `from:` queries as fit X's 512-character limit."""
    out: list[tuple[str, ...]] = []
    cur: list[str] = []
    for h in CREATORS:
        if cur and len(build_query([*cur, h])) > x_search.QUERY_MAX:
            out.append(tuple(cur))
            cur = []
        cur.append(h)
    if cur:
        out.append(tuple(cur))
    return out


def build_query(handles) -> str:
    return "(" + " OR ".join(f"from:{h}" for h in handles) + ")" + x_search.FILTERS


def due_slot(now: datetime, last_run: datetime | None, hours: list[int]) -> int | None:
    """Index of the scheduled hour this run should serve, or None if it is not due.
    A run serves the latest listed hour already passed today, once: a duplicate dispatch doesn't
    pay twice, and a late run still fetches."""
    passed = [i for i, h in enumerate(hours) if h <= now.hour]
    if not passed:
        return None
    i = passed[-1]
    due_at = now.replace(hour=hours[i], minute=0, second=0, microsecond=0)
    return i if last_run is None or last_run < due_at else None


def group_for(now: datetime, slot: int, n_groups: int, n_slots: int) -> int:
    """Rotate through the groups across slots and days, so every group gets its turn even when
    there are more groups than daily runs."""
    day = now.toordinal()
    return (day * n_slots + slot) % n_groups


def window(n_groups: int, n_slots: int) -> timedelta:
    """How far back a search looks: the usual time since this group's last turn, plus 2 hours of
    overlap. Looking further back would buy posts an earlier search already paid for."""
    return timedelta(hours=min(24 * 7 - 1, -(-24 * n_groups // max(1, n_slots)) + 2))


def worst_case(n_posts: int) -> float:
    return n_posts * (x_search.PRICE_POST + x_search.PRICE_USER)


def trusted(author: Author | None) -> bool:
    """A post counts only if its author is on the list and the account looks like the real one."""
    if author is None or author.handle.lower() not in CREATOR_BY_HANDLE:
        return False
    return (author.followers or 0) >= MIN_FOLLOWERS


_URL = re.compile(r"https?://\S+")


def to_items(raw: list[dict], authors: dict[str, Author]) -> list[Item]:
    """Search results -> Radar items. The post's outbound links go on the body's later lines, so a
    creator post that links a launch merges with that launch's other sources (jobs/links.py)."""
    out = []
    for r in raw:
        a = authors.get(r["author_id"])
        if not trusted(a):
            continue
        text = r["text"].replace("\x00", "")
        title = " ".join(_URL.sub("", text).split())[:200]
        if len(title) < 20:                    # a bare link or emoji says nothing to cluster on
            continue
        out.append(Item(
            source="x", external_id=r["id"], url=f"https://x.com/{a.handle}/status/{r['id']}",
            title=title, body="\n".join([text, *r["links"]]), author=a.handle, author_followers=a.followers,
            likes=r["likes"], reposts=r["reposts"], comments=r["replies"], posted_at=r["posted_at"],
        ))
    return out


def fetch(xs: x_search.XSearch, budget: Budget, now: datetime, group: tuple[str, ...],
          cached_authors, save_authors, conn, since: timedelta = timedelta(hours=26)) -> list[Item]:
    """One search over one group, then profiles for authors not cached. Spend goes through `budget`."""
    n = posts_per_run()
    if not budget.can_spend(worst_case(n)):
        log.warning("creators: over budget; skipping")
        return []
    raw = xs.search(build_query(group), now - since, n)
    budget.record("x_creators_search", xs.take_unrecorded())
    ids = sorted({r["author_id"] for r in raw if r["author_id"]})
    authors = cached_authors(conn, "x", ids, now)
    missing = [i for i in ids if i not in authors]
    if missing:
        fresh = xs.users(missing)
        budget.record("x_creators_users", xs.take_unrecorded())
        save_authors(conn, "x", fresh, now)
        conn.commit()
        authors.update(fresh)
    items = to_items(raw, authors)
    log.info("creators: kept %d of %d posts from %d accounts", len(items), len(raw), len(group))
    return items
