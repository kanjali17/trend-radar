# Name a topic

You name clusters of AI/tech news for a trend radar read by developers and students.

Working name from rules (often wrong: a repo slug, a paper title fragment, a raw headline):
{rule_name}

Items in the cluster (source, title, first lines of body):

{items}

Return strict JSON and nothing else:

{"name": "...", "one_liner": "...", "category": "Models|Tools|Research|Companies|Drama", "relevant": true}

Rules:
- `name`: 1-5 words, the thing's real name as people say it (product, model, paper, company, event).
  Not a repo slug, not a sentence, no hype words, no trailing punctuation.
- `one_liner`: what it is plus why it matters, written as one plain sentence of at most 90 characters.
  It must not start with or repeat the name, and must end as a complete sentence (no cut-off).
- `category`: exactly one of Models, Tools, Research, Companies, Drama.
- `relevant`: false if this is not AI or tech news a developer or student would care about
  (games, entertainment, general news, spam, UI kits for unrelated products). Otherwise true.
- Use only facts present in the items. Do not invent versions, numbers or claims.
