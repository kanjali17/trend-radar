import { test } from "node:test";
import assert from "node:assert/strict";
import fc from "fast-check";
import { mergeAll, mergeValue, SYNCED_KEYS } from "./merge.ts";

test("lists keep the account's order and add what this browser picked", () => {
  assert.deepEqual(mergeValue("tr.interests", ["python", "infra"], ["infra", "robotics"]), ["infra", "robotics", "python"]);
  assert.deepEqual(mergeValue("tr.follows", ["a"], undefined), ["a"]);
  assert.deepEqual(mergeValue("tr.follows", undefined, ["b"]), ["b"]);
});

test("a corrupt copy on one side never wipes good data on the other", () => {
  assert.deepEqual(mergeValue("tr.interests", "oops", ["python"]), ["python"]);
  assert.deepEqual(mergeValue("tr.interests", ["python"], { bad: 1 }), ["python"]);
  assert.deepEqual(mergeValue("tr.concepts", 3, { RAG: { term: "RAG" } }), { RAG: { term: "RAG" } });
});

test("a concept opened on both devices keeps every trend it appeared in and the newer definition", () => {
  const local = { RAG: { term: "RAG", definition: "new", openedAt: "2026-12-12T10:00:00Z", trends: [{ slug: "a", name: "A" }] } };
  const remote = {
    RAG: { term: "RAG", definition: "old", openedAt: "2026-12-01T10:00:00Z", trends: [{ slug: "b", name: "B" }, { slug: "a", name: "A" }] },
    LoRA: { term: "LoRA", definition: "d", openedAt: "2026-12-02T00:00:00Z", trends: [] },
  };
  const out = mergeValue("tr.concepts", local, remote);
  assert.equal(out.RAG.definition, "new");
  assert.deepEqual(out.RAG.trends.map((t) => t.slug), ["b", "a"]);
  assert.ok(out.LoRA);
});

test("the more recent visit wins and onboarding counts as done if either side finished it", () => {
  assert.equal(mergeValue("tr.visit", { seenAt: 5 }, { seenAt: 9 }).seenAt, 9);
  assert.equal(mergeValue("tr.visit", { seenAt: 12 }, { seenAt: 9 }).seenAt, 12);
  assert.equal(mergeValue("tr.onboarded", "done", null), "done");
  assert.equal(mergeValue("tr.onboarded", null, "done"), "done");
});

test("a Signal card read on either device stays read", () => {
  assert.deepEqual(mergeValue("tr.signalRead", { d1: ["a"], d2: ["x"] }, { d1: ["b"] }), { d1: ["b", "a"], d2: ["x"] });
});

test("mergeAll pushes only keys the account lacks or that changed", () => {
  const { values, push } = mergeAll({ "tr.interests": ["python"], "tr.follows": ["a"] }, { "tr.follows": ["a"], "tr.stack": ["Rust"] });
  assert.deepEqual(values, { "tr.interests": ["python"], "tr.follows": ["a"], "tr.stack": ["Rust"] });
  assert.deepEqual(push, ["tr.interests"]);
});

const strs = fc.array(fc.constantFrom("python", "infra", "robotics", "a", "b", "c"), { maxLength: 6 });

test("property: merging lists loses nothing either side had and adds nothing new", () => {
  fc.assert(
    fc.property(fc.constantFrom(...SYNCED_KEYS.filter((k) => !["tr.concepts", "tr.visit", "tr.seen", "tr.onboarded", "tr.signalRead", "tr.hidden"].includes(k))), strs, strs, (key, l, r) => {
      const out = mergeValue(key, l, r);
      assert.deepEqual(new Set(out), new Set([...l, ...r]));
      assert.equal(out.length, new Set(out).size);
    }),
  );
});

test("property: merging twice gives the same result as merging once", () => {
  fc.assert(
    fc.property(strs, strs, (l, r) => {
      const once = mergeAll({ "tr.interests": l }, { "tr.interests": r });
      const twice = mergeAll({ "tr.interests": l }, once.values);
      assert.deepEqual(twice.values, once.values);
      assert.deepEqual(twice.push, []);
    }),
  );
});

test("the database accepts exactly the keys the app syncs", async () => {
  const { readFile, readdir } = await import("node:fs/promises");
  // The newest migration that sets the user_state key list is the one in force.
  const dir = new URL("../../../db/migrations/", import.meta.url);
  const files = (await readdir(dir)).filter((f) => f.endsWith(".sql")).sort().reverse();
  let sql = "";
  for (const f of files) {
    sql = await readFile(new URL(f, dir), "utf8");
    if (/user_state/.test(sql) && /key in \(/.test(sql)) break;
  }
  const listed = sql.match(/key in \(([^)]*)\)/)[1].match(/'([^']+)'/g).map((k) => k.slice(1, -1));
  assert.deepEqual(listed.sort(), [...SYNCED_KEYS].sort());
});
