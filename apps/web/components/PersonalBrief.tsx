"use client";
import { useState } from "react";
import { EMPTY, useLocal, useStorageAvailable } from "@/lib/local";
import type { RankedTopic } from "@/lib/radar";
import { parseProfile, stack, recallMatch } from "@/lib/personal";

export const savedKey = "tr.savedStories",
  recallKey = "tr.recallTopics",
  stackKey = "tr.stack";

export function Save({ slug }: { slug: string }) {
  const [list, set] = useLocal<string[]>(savedKey, EMPTY);
  const saved = list.includes(slug);
  if (!useStorageAvailable()) return null;
  return (
    <button
      className="text-sm text-blue font-semibold p-2"
      aria-pressed={saved}
      onClick={() =>
        set((prev) =>
          saved ? prev.filter((x) => x !== slug) : [slug, ...prev],
        )
      }
    >
      {saved ? "Saved ✓" : "Save"}
    </button>
  );
}

export function PersonalBrief({ topics }: { topics: RankedTopic[] }) {
  const [current, set] = useLocal<string[]>(recallKey, EMPTY);
  const [tools, setTools] = useLocal<string[]>(stackKey, EMPTY);
  const [choices, preview] = useState<string[]>([]);
  const [checked, select] = useState<string[]>([]);
  const [error, report] = useState("");
  if (!useStorageAvailable())
    return <p>Enable browser storage to personalize this edition.</p>;
  async function review(file: File) {
    preview([]);
    select([]);
    report("");
    try {
      if (file.size > 2048) throw Error();
      const labels = parseProfile(await file.text());
      preview(labels);
      if (!labels.length) report("No suggestions in this profile.");
    } catch {
      report(
        "Choose a topic profile from the Recall helper. Raw history is unsupported.",
      );
    }
  }
  const matches = (label: string) =>
    topics.filter((t) => recallMatch(t, [label]));
  return (
    <div className="personal">
      <div className="flex items-center flex-wrap gap-3">
        <b>My stack</b>
        {stack.map((s) => (
          <button
            key={s}
            aria-pressed={tools.includes(s)}
            onClick={() =>
              setTools(
                tools.includes(s)
                  ? tools.filter((x) => x !== s)
                  : [...tools, s],
              )
            }
          >
            {s}
          </button>
        ))}
      </div>
      <details className="mt-3">
        <summary>
          Recall ·{" "}
          {current.length
            ? current.join(" / ")
            : "Suggest topics from this Mac"}
        </summary>
        <p className="my-3">
          Choose a Recall topic file to see which stories match before you
          decide. The helper looks for repeated browser activity over 14 days. A
          match can be incidental.
        </p>
        <p>
          Only labels you approve stay in this browser. Import again to refresh.
          New picks replace previous Recall picks.
        </p>
        <details className="my-2">
          <summary>Create or refresh a topic file</summary>
          <p>
            From the Since checkout on your Mac, run{" "}
            <code>
              python3 scripts/recall_interests.py --output
              Recall-interests-$(date +%s).json
            </code>{" "}
            with your Recall profile selected.
          </p>
        </details>
        <input
          className="block w-full my-3 file:underline"
          type="file"
          accept=".json"
          aria-label="Recall profile"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void review(f);
          }}
        />
        {error && <p role="alert">{error}</p>}
        {!!choices.length && (
          <fieldset className="grid gap-3 my-3">
            <legend className="font-bold mb-2">Choose topics to use</legend>
            {choices.map((s) => {
              const hits = matches(s);
              return (
                <label className="cursor-pointer" key={s}>
                  <input
                    aria-label={s}
                    type="checkbox"
                    checked={checked.includes(s)}
                    onChange={() =>
                      select(
                        checked.includes(s)
                          ? checked.filter((x) => x !== s)
                          : [...checked, s],
                      )
                    }
                  />{" "}
                  <b>{s}</b> ·{" "}
                  {hits.length ? hits.length + " today" : "No matches today"}
                  {hits.length > 0 && (
                    <span className="block ml-5 text-muted">
                      {hits
                        .slice(0, 3)
                        .map((t) => t.name)
                        .join(" · ")}
                      {hits.length > 3 ? " …" : ""}
                    </span>
                  )}
                </label>
              );
            })}
            <button
              disabled={!checked.length}
              onClick={() => {
                set(checked);
                preview([]);
                select([]);
              }}
            >
              Apply picks
            </button>
            <button
              onClick={() => {
                preview([]);
                select([]);
              }}
            >
              Cancel
            </button>
          </fieldset>
        )}
        {!!current.length && (
          <button
            onClick={() => {
              set([]);
              preview([]);
              select([]);
            }}
          >
            Forget Recall picks
          </button>
        )}
      </details>
    </div>
  );
}
