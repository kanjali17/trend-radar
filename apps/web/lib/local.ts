"use client";
import { useCallback, useSyncExternalStore } from "react";

/** localStorage-backed state shared across components and tabs (no accounts in v1). */
const listeners = new Set<() => void>();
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

function read<T>(key: string, fallback: T): T {
  const raw = window.localStorage.getItem(key);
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
      window.localStorage.setItem(key, JSON.stringify(v));
      listeners.forEach((l) => l());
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
} as const;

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
