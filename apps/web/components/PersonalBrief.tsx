"use client";
import { useState } from "react";
import { EMPTY, useLocal, useStorageAvailable } from "@/lib/local";
import { parseProfile, stack } from "@/lib/personal";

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

export function PersonalBrief() {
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
          Run <code>python3 scripts/recall_interests.py</code> in the Trend
          Radar checkout on your Mac. It checks the past 14 days for repeated
          browser matches. Choose the resulting Recall-interests.json here.
        </p>
        <p>
          Only labels you approve stay in this browser. Import again to refresh.
          New picks replace previous Recall picks.
        </p>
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
          <fieldset className="flex flex-wrap gap-4 my-3">
            <legend className="font-bold mb-2">Choose topics to use</legend>
            {choices.map((s) => (
              <label key={s}>
                <input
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
                {s}
              </label>
            ))}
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
