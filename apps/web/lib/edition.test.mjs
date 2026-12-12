import test from "node:test";
import assert from "node:assert/strict";
import { editionLead } from "./citations.ts";

test("The front page keeps decimal model names and every reference on the original summary block", () => {
  const block = { text: "Model 6.3 is available. More details follow.", source_ids: [7, 8] };
  assert.deepEqual(editionLead([block], { 7: 1, 8: 2 }), {
    text: "Model 6.3 is available.",
    source_ids: [7, 8],
  });
  assert.equal(editionLead([block], { 7: 1 }), null);
  assert.equal(editionLead([{ ...block, source_ids: [] }], {}), null);
  assert.equal(block.text, "Model 6.3 is available. More details follow.");
});
