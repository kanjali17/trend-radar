import { test } from "node:test";
import assert from "node:assert/strict";
import { readableStory } from "./citations.ts";
import { personalize, recallMatch, parseProfile } from "./personal.ts";

const source = { id: 17, kind: "primary", url: "https://example.com/report" };
const sentence = {
  text: "The model runs locally on a phone.",
  source_ids: [17],
};
const ex = { summary: [sentence], legit_verdict: "verified" };

test("no empty, placeholder, dangling, non-HTTP or one-source stories reach the index", () => {
  assert.equal(readableStory(1, ex, [source]), null);
  for (const bad of [
    null,
    {},
    { summary: [] },
    { summary: [{ ...sentence, source_ids: [17, 42] }] },
    {
      summary: [{ ...sentence, text: "No summary available for this topic." }],
    },
    { summary: [{ ...sentence, text: "No information available yet." }] },
    { summary: [{ ...sentence, text: "[1]" }] },
  ])
    assert.equal(readableStory(2, bad, [source]), null);
  for (const url of ["", "broken", "javascript:void(0)"])
    assert.equal(readableStory(2, ex, [{ ...source, url }]), null);
});
test("a cited plain-language explanation can stand alone but never creates a verdict", () => {
  const story = readableStory(2, { ...ex, summary: [], eli5: [sentence] }, [
    source,
  ]);
  assert.deepEqual(story.lead, sentence);
  assert.deepEqual(story.explainer.summary, [sentence]);
  assert.deepEqual(story.explainer.eli5, []);
  assert.equal(story.explainer.legit_verdict, "too_early");
});
test("Recall requires a concrete match, not a shared broad category", () => {
  const t = {
    name: "Example",
    slug: "example",
    source_count: 2,
    rank: 1,
    glossaryTerms: [],
    interest_tags: ["llm-apps"],
    lead: sentence,
  };
  assert.equal(personalize([t], [], ["llm-apps"], [], [], []).length, 0);
  const speech = { ...t, name: "Cohere Transcribe 2.0" };
  const labels = parseProfile(
    JSON.stringify({ version: 1, topics: ["Speech recognition", "ChatGPT"] }),
  );
  assert.deepEqual(recallMatch(speech, labels), {
    label: "Speech recognition",
    term: "transcribe",
  });
  assert.equal(recallMatch({ ...t, name: "Unrelated" }, ["Unknown"]), null);
  assert.equal(
    personalize([speech], [], labels, [], [], [])[0].explanation,
    "Recall · Speech recognition → transcribe",
  );
});
