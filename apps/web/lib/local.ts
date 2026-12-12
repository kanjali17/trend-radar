"use client";
import { useCallback, useSyncExternalStore } from "react";

/**
 * localStorage-backed state shared across components and tabs. For a signed-in reader, lib/sync.ts
 * copies the synced keys to their account: it listens with onLocalWrite and writes with writeLocal.
 */
const listeners = new Set<() => void>();
const writeHooks = new Set<(key: string) => void>();

/** Run `fn` after every write made through useLocal (not after writeLocal). Returns an unsubscribe. */
export function onLocalWrite(fn: (key: string) => void): () => void {
  writeHooks.add(fn);
  return () => writeHooks.delete(fn);
}

/** Read a stored value (undefined when absent or unreadable). Client only. */
export function readLocal(key: string): unknown {
  const raw = getRaw(key);
  if (raw == null) return undefined;
  try {
    return JSON.parse(raw);
  } catch {
    return undefined;
  }
}

/** Write or remove (`undefined`) stored values and re-render every useLocal reader, without write hooks. */
export function writeLocal(values: Record<string, unknown>): void {
  for (const [key, v] of Object.entries(values)) {
    try {
      if (v === undefined) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, JSON.stringify(v));
    } catch {
      // storage full or blocked: the account copy still holds it
    }
  }
  listeners.forEach((l) => l());
}
const cache = new Map<string, { raw: string | null; value: unknown }>();

function subscribe(cb: () => void) {
  listeners.add(cb);
  const onStorage = () => cb();
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", onStorage);
  };
}

function getRaw(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null; // storage blocked (privacy mode, sandboxed iframe): behave like an empty store
  }
}

function read<T>(key: string, fallback: T): T {
  const raw = getRaw(key);
  const hit = cache.get(key);
  if (hit && hit.raw === raw) return hit.value as T;
  let value: T = fallback;
  try {
    value = raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    value = fallback;
  }
  cache.set(key, { raw, value });
  return value;
}

export function useLocal<T>(key: string, fallback: T): [T, (next: T | ((prev: T) => T)) => void, boolean] {
  const value = useSyncExternalStore(subscribe, () => read(key, fallback), () => fallback);
  const hydrated = useSyncExternalStore(subscribe, () => true, () => false);
  const set = useCallback(
    (next: T | ((prev: T) => T)) => {
      const prev = read(key, fallback);
      const v = typeof next === "function" ? (next as (p: T) => T)(prev) : next;
      try {
        window.localStorage.setItem(key, JSON.stringify(v));
      } catch {
        return; // storage full or blocked: keep the old value rather than crash
      }
      listeners.forEach((l) => l());
      writeHooks.forEach((h) => h(key));
    },
    [key, fallback],
  );
  return [value, set, hydrated];
}

export interface Concept {
  term: string;
  definition: string;
  area: string;
  trends: { slug: string; name: string }[];
  openedAt: string;
}

export const KEYS = {
  interests: "tr.interests",
  follows: "tr.follows",
  concepts: "tr.concepts",
  /** Last radar view and the baseline for "Since your last visit" (lib/visits.ts VisitState). */
  visit: "tr.visit",
  /** Heat and verdict of each followed topic when the user last looked at it (lib/visits.ts SeenMap). */
  seen: "tr.seen",
  /** "done" once the first-run interests picker was finished or skipped. */
  onboarded: "tr.onboarded",
  /** Signal cards read in the latest run: { [runDay]: slug[] } (lib/signal.ts). */
  signalRead: "tr.signalRead",
  /** Local days the reader reached "You're caught up", for the streak (lib/signal.ts streak). */
  caughtUp: "tr.caughtUp",
  /** Companies the reader follows in "From the labs" (lib/labs.ts COMPANIES); empty means all. */
  companies: "tr.companies",
} as const;

let storageOk: boolean | null = null;
/** Whether localStorage can actually be written (false in some privacy modes). Client only. */
function canStore(): boolean {
  if (storageOk == null) {
    try {
      const k = "tr.__probe";
      window.localStorage.setItem(k, "1");
      window.localStorage.removeItem(k);
      storageOk = true;
    } catch {
      storageOk = false;
    }
  }
  return storageOk;
}
const noop = () => () => {};
/** True after hydration when localStorage works; false during SSR and when storage is blocked. */
export function useStorageAvailable(): boolean {
  return useSyncExternalStore(noop, canStore, () => false);
}

export const EMPTY: never[] = [];

/** Current time on the client, ticking every minute; null during SSR/prerender. */
let nowValue = 0;
const nowSubs = new Set<() => void>();
let nowTimer: ReturnType<typeof setInterval> | null = null;
function subscribeNow(cb: () => void) {
  nowSubs.add(cb);
  if (!nowTimer) {
    nowValue = Date.now();
    nowTimer = setInterval(() => {
      nowValue = Date.now();
      nowSubs.forEach((s) => s());
    }, 60_000);
  }
  return () => {
    nowSubs.delete(cb);
    if (!nowSubs.size && nowTimer) {
      clearInterval(nowTimer);
      nowTimer = null;
    }
  };
}
export function useNow(): number | null {
  return useSyncExternalStore(subscribeNow, () => nowValue || (nowValue = Date.now()), () => null);
}
