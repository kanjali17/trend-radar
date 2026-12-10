// Run: node --test lib/*.test.mjs   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_SITE_URL, briefSentences, buildFeedItems, groupByCategory, parseCategory, renderFeed, siteOrigin, xmlEscape,
} from "./brief.ts";

const CATS = ["Models", "Tools", "Research", "Companies", "Drama"];
const trend = (slug, category, over = {}) => ({
  slug, name: slug.toUpperCase(), one_liner: "One liner.", category, heat: 50, updated_at: "2026-12-10T08:00:00Z",
  verdict: "too_early", action: null, sentences: [{ text: "First sentence.", cites: [{ n: 1, url: "https://a.example/x" }] }], ...over,
});

test("xmlEscape escapes markup and strips illegal control characters", () => {
  assert.equal(xmlEscape(`a & b < c > "d" 'e'`), "a &amp; b &lt; c &gt; &quot;d&quot; &apos;e&apos;");
  assert.equal(xmlEscape("ok\u0000\u0008\u000Bx\ty\n"), "okx\ty\n");
  assert.equal(xmlEscape("]]></description>"), "]]&gt;&lt;/description&gt;");
});

test("siteOrigin uses the env value, trims slashes, and falls back to the default", () => {
  assert.equal(siteOrigin("https://example.com/"), "https://example.com");
  assert.equal(siteOrigin(undefined), DEFAULT_SITE_URL);
  assert.equal(siteOrigin("javascript:alert(1)"), DEFAULT_SITE_URL);
  assert.equal(siteOrigin("  "), DEFAULT_SITE_URL);
});

test("parseCategory accepts only exact known categories", () => {
  assert.equal(parseCategory("Models", CATS), "Models");
  assert.equal(parseCategory("models", CATS), null);
  assert.equal(parseCategory("", CATS), null);
  assert.equal(parseCategory(null, CATS), null);
});

test("briefSentences keeps two cited sentences, numbers links, drops unlinked ones", () => {
  const num = { 10: 2, 11: 1, 12: 3 };
  const urls = { 10: "https://b.example", 11: "https://a.example", 12: "javascript:alert(1)" };
  const summary = [
    { text: "No usable link.", source_ids: [12] },
    { text: "Two sources.", source_ids: [10, 11, 10] },
    { text: "Unknown source.", source_ids: [99] },
    { text: "Second kept.", source_ids: [11] },
    { text: "Third is over the cap.", source_ids: [11] },
  ];
  const out = briefSentences(summary, num, urls);
  assert.deepEqual(out.map((s) => s.text), ["Two sources.", "Second kept."]);
  assert.deepEqual(out[0].cites, [{ n: 1, url: "https://a.example" }, { n: 2, url: "https://b.example" }]);
});

test("groupByCategory follows category order, keeps rank inside groups, puts uncategorised last", () => {
  const groups = groupByCategory(
    [trend("a", "Tools"), trend("b", "Models"), trend("c", null), trend("d", "Tools"), trend("e", "Mystery")], CATS,
  );
  assert.deepEqual(groups.map((g) => g.category), ["Models", "Tools", "Other"]);
  assert.deepEqual(groups[1].trends.map((t) => t.slug), ["a", "d"]);
  assert.deepEqual(groups[2].trends.map((t) => t.slug), ["c", "e"]);
  assert.deepEqual(groupByCategory([], CATS), []);
});

test("buildFeedItems builds absolute links and the description from one-liner and first sentence with its citations", () => {
  const [item] = buildFeedItems([trend("gpt 6", "Models")], "https://x.example");
  assert.equal(item.title, "GPT 6");
  assert.equal(item.link, "https://x.example/t/gpt%206");
  assert.equal(item.description, 'One liner. First sentence. <a href="https://a.example/x">[1]</a>');
  assert.equal(item.pubDate, "Thu, 10 Dec 2026 08:00:00 GMT");
  const [bare] = buildFeedItems([trend("b", null, { one_liner: null, updated_at: "nope" })], "https://x.example");
  assert.equal(bare.description, 'First sentence. <a href="https://a.example/x">[1]</a>');
  assert.equal(bare.pubDate, null);
});

test("renderFeed escapes content and produces an empty channel with no items", () => {
  const items = buildFeedItems([trend("a&b", "Models", { name: "A <b> & C" })], "https://x.example");
  const xml = renderFeed({
    title: "T & T", link: "https://x.example/brief", selfLink: "https://x.example/feed.xml?category=Models",
    description: "d", items, buildDate: new Date("2026-12-10T09:00:00Z"),
  });
  assert.match(xml, /^<\?xml version="1.0" encoding="UTF-8"\?>/);
  assert.ok(xml.includes("<title>A &lt;b&gt; &amp; C</title>"));
  assert.ok(xml.includes("<title>T &amp; T</title>"));
  assert.ok(xml.includes("<link>https://x.example/t/a%26b</link>"));
  const empty = renderFeed({ title: "t", link: "https://x.example", selfLink: "https://x.example/feed.xml", description: "d", items: [], buildDate: new Date(0) });
  assert.ok(!empty.includes("<item>"));
  assert.ok(empty.includes("</channel>\n</rss>"));
});
