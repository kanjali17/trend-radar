"use client";
import { useState } from "react";
import { InterestChips } from "./InterestsSheet";
import { EMPTY, KEYS, useLocal, useStorageAvailable } from "@/lib/local";
import { useAccount } from "@/lib/account";
import { useSyncStatus } from "@/lib/sync";
import { SavedWhere } from "./Account";

const MAX_PICKS = 3;
type Stage = "pick" | "done";

/**
 * First-run welcome: pick up to 3 interests.
 * Shown once, only to people with no interests or follows yet, and only when localStorage works.
 * For a signed-in reader it waits for their account's picks to load, so a new device doesn't ask again.
 * Nothing renders on the server, and nothing covers the page (no backdrop), so crawlers and
 * screenshots see the normal radar.
 */
export function Onboarding() {
  const storageOk = useStorageAvailable();
  const [onboarded, setOnboarded] = useLocal<string | null>(KEYS.onboarded, null);
  const [interests] = useLocal<string[]>(KEYS.interests, EMPTY);
  const [follows] = useLocal<string[]>(KEYS.follows, EMPTY);
  const account = useAccount();
  const sync = useSyncStatus();
  const settled = account.status === "signed-out" || (account.status === "signed-in" && (sync === "saved" || sync === "offline"));
  const [stage, setStage] = useState<Stage | null>(null);
  // Decide once, after hydration: picking interests during the welcome must not hide it.
  if (stage === null && storageOk && settled) {
    setStage(!onboarded && interests.length === 0 && follows.length === 0 ? "pick" : "done");
  }

  const finish = () => {
    setOnboarded("done");
    setStage("done");
  };

  if (stage === "pick") return <Welcome picked={interests.length} onDone={finish} />;
  return null;
}

function Welcome({ picked, onDone }: { picked: number; onDone: () => void }) {
  return (
    <section aria-labelledby="welcome-title" className="card fade-in mb-4 border-blue/40 p-5"
      onKeyDown={(e) => e.key === "Escape" && onDone()}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="welcome-title" className="text-base font-bold">Welcome to Since</h2>
          <p className="mt-1 text-sm text-muted">
            Pick up to {MAX_PICKS} things you work on. Matching trends get “Affects you” and fill the For you tab.
          </p>
        </div>
        <button onClick={onDone} className="shrink-0 text-[13px] text-muted hover:text-ink2">Skip</button>
      </div>
      <div className="mt-4"><InterestChips max={MAX_PICKS} /></div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button onClick={onDone} disabled={!picked} className="h-9 rounded-lg bg-blue px-4 text-[13px] font-semibold text-white disabled:opacity-40">
          Done
        </button>
        <span className="text-xs text-faint" aria-live="polite">{picked}/{MAX_PICKS} picked · <SavedWhere /></span>
      </div>
    </section>
  );
}
