// Pure rules for combining this browser's saved state with a reader's account (lib/sync.ts).
// No imports with side effects: the unit tests load this module directly with Node's type stripping.

/** Every localStorage key that follows a signed-in reader to their account. */
export const SYNCED_KEYS = [
  "tr.interests",
  "tr.follows",
  "tr.concepts",
  "tr.visit",
  "tr.seen",
  "tr.onboarded",
  "tr.signalRead",
  "tr.caughtUp",
  "tr.companies",
  "tr.savedStories",
  "tr.recallTopics",
  "tr.stack",
  "tr.hidden",
] as const;
export type SyncedKey = (typeof SYNCED_KEYS)[number];

export function isSyncedKey(key: string): key is SyncedKey {
  return (SYNCED_KEYS as readonly string[]).includes(key);
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
const isStrings = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string");
const ms = (v: unknown) => {
  const n = typeof v === "number" ? v : typeof v === "string" ? Date.parse(v) : NaN;
  return Number.isFinite(n) ? n : 0;
};

/** The account's list first, then anything this browser added. No duplicates. */
function union(remote: string[], local: string[]): string[] {
  return [...new Set([...remote, ...local])];
}

/**
 * The value to keep when someone signs in on a browser that already holds state from before they
 * signed in. Nothing the reader picked on either side is lost: lists are joined, opened concepts and
 * read cards are joined, and for a single value the newer one wins. `undefined` means no value
 * on that side. Values of an unexpected shape are ignored so a corrupt copy can't wipe a good one.
 */
export function mergeValue(key: SyncedKey, local: unknown, remote: unknown): unknown {
  if (local === undefined || local === null) return remote;
  if (remote === undefined || remote === null) return local;
  switch (key) {
    case "tr.interests":
    case "tr.follows":
    case "tr.caughtUp":
    case "tr.companies":
    case "tr.savedStories":
    case "tr.recallTopics":
    case "tr.stack":
      if (!isStrings(remote)) return isStrings(local) ? local : remote;
      if (!isStrings(local)) return remote;
      return union(remote, local);
    case "tr.concepts": {
      // { [term]: Concept }: keep every term; for one opened on both, keep both trend lists.
      if (!isObj(remote)) return isObj(local) ? local : remote;
      if (!isObj(local)) return remote;
      const out: Record<string, unknown> = { ...remote };
      for (const [term, c] of Object.entries(local)) {
        const r = out[term];
        if (!isObj(r) || !isObj(c)) {
          out[term] = r ?? c;
          continue;
        }
        const trends = [...(Array.isArray(r.trends) ? r.trends : []), ...(Array.isArray(c.trends) ? c.trends : [])];
        const seen = new Set<string>();
        out[term] = {
          ...(ms(c.openedAt) > ms(r.openedAt) ? c : r),
          trends: trends.filter((t) => isObj(t) && typeof t.slug === "string" && !seen.has(t.slug) && !!seen.add(t.slug)),
        };
      }
      return out;
    }
    case "tr.signalRead": {
      // { [runDay]: slug[] }: a card read on either device stays read.
      if (!isObj(remote)) return isObj(local) ? local : remote;
      if (!isObj(local)) return remote;
      const out: Record<string, unknown> = { ...remote };
      for (const [day, slugs] of Object.entries(local)) {
        const r = out[day];
        out[day] = isStrings(r) && isStrings(slugs) ? union(r, slugs) : (r ?? slugs);
      }
      return out;
    }
    case "tr.hidden":
      // { [slug]: dismissal }: a story dismissed on either device stays dismissed.
      if (!isObj(remote)) return isObj(local) ? local : remote;
      if (!isObj(local)) return remote;
      return { ...local, ...remote };
    case "tr.seen":
      // { [slug]: mark }: the account's marks are the reader's latest look; add marks only seen here.
      if (!isObj(remote)) return isObj(local) ? local : remote;
      if (!isObj(local)) return remote;
      return { ...local, ...remote };
    case "tr.visit":
      // A single snapshot: keep the more recent visit.
      if (!isObj(remote)) return local;
      if (!isObj(local)) return remote;
      return ms(local.seenAt) > ms(remote.seenAt) ? local : remote;
    case "tr.onboarded":
      return remote || local;
  }
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/**
 * Merge every synced key. Returns what to write to this browser and which keys the account needs
 * (keys whose merged value differs from what the account holds).
 */
export function mergeAll(
  local: Partial<Record<SyncedKey, unknown>>,
  remote: Partial<Record<SyncedKey, unknown>>,
): { values: Partial<Record<SyncedKey, unknown>>; push: SyncedKey[] } {
  const values: Partial<Record<SyncedKey, unknown>> = {};
  const push: SyncedKey[] = [];
  for (const key of SYNCED_KEYS) {
    const v = mergeValue(key, local[key], remote[key]);
    if (v === undefined || v === null) continue;
    values[key] = v;
    if (!same(v, remote[key])) push.push(key);
  }
  return { values, push };
}
