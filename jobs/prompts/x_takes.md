# Find notable X posts about a trend

Search X for the most-engaged recent posts that give a clear opinion about this topic:

**{name}**: {one_liner}
Keywords: {keywords}

Find up to {max_posts} posts. Include both bullish takes (excited, impressed, "this works") and
skeptical takes (doubts, failed reproductions, caveats). Prefer posts by people with relevant
expertise and posts with real engagement. Skip spam, giveaways and pure link-drops.

Reply with only a JSON array, no prose:

[{"url": "https://x.com/<handle>/status/<id>", "handle": "<handle without @>", "name": "<display name>",
  "role": "<what they do, if their bio says, else null>", "text": "<the post text, under 280 chars>",
  "side": "bull" | "bear", "likes": <int or null>}]

Only include posts you actually found in search results. Never invent a URL.
