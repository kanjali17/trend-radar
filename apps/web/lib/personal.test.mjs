import {test} from "node:test";
import assert from "node:assert/strict";
import {parseProfile,personalize} from "./personal.ts";

test("only known topic labels cross the import boundary",()=>{
  const profile={version:1,topics:["python","python","OpenAI"]};
  assert.deepEqual(parseProfile(JSON.stringify(profile)),["python","OpenAI"]);
  for(const value of [null,{...profile,url:"private"},{...profile,topics:["arbitrary text"]},{...profile,version:2},{...profile,topics:[1]}]){
    assert.throws(()=>parseProfile(JSON.stringify(value)));
  }
});
const topic=(slug,rank,interest_tags=[])=>({slug,name:slug,rank,source_count:2,glossaryTerms:[],interest_tags});
test("new matches come first without changing public ranks or admitting singletons",()=>{
 const topics=[topic("GPT-6",1),topic("Claude",2),topic("Python",3),{...topic("OpenAI",4),source_count:1}];
 const hits=personalize(topics,["Anthropic"],["OpenAI","python"],[],[],["Python"]);
 assert.deepEqual(hits.map(x=>x.t.rank),[3,2,1]);
 assert.equal(hits[2].reason,"Recall · OpenAI");
 assert.deepEqual(topics.map(t=>t.rank),[1,2,3,4]);
 assert.equal(personalize(topics,[],[],[],[],[]).length,0);
});
test("saved tags seed related stories and word boundaries exclude substrings",()=>{
 const topics=[topic("Rustic",1),topic("A",2,["mobile"]),topic("B",3,["mobile"])];
 assert.deepEqual(personalize(topics,["Rust"],[],[],["B"],[]).map(x=>x.t.slug),["B","A"]);
});
