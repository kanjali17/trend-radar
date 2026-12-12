"use client";
import { useSyncExternalStore } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import { onLocalWrite, readLocal, writeLocal } from "./local";
import { isSyncedKey, mergeAll, SYNCED_KEYS, type SyncedKey } from "./merge";

/**
 * Copies a signed-in reader's saved state between this browser and their account (table user_state,
 * db/migrations/0013). The browser copy is what the page renders, so the app works the same signed in
 * or out, and offline. Rules:
 * - First sign-in on this browser: merge what's here with the account (lib/merge.ts), so picks made
 *   before signing in are kept.
 * - After that the account is the truth: on load and when the tab comes back, pending writes go up
 *   first, then the account's values replace the local copy.
 * - Every change is written to the account half a second later; failed writes stay pending.
 * - Signing out removes the synced keys from this browser, so the next person sees a fresh page.
 */
const OWNER = "tr.syncUser"; // whose state this browser holds
const PENDING = "tr.syncPending"; // keys changed here but not yet saved to the account

export type SyncStatus = "idle" | "syncing" | "saved" | "offline";
let status: SyncStatus = "idle";
const subs = new Set<() => void>();
function setStatus(s: SyncStatus) {
  if (s === status) return;
  status = s;
  subs.forEach((f) => f());
}
export function useSyncStatus(): SyncStatus {
  return useSyncExternalStore(
    (cb) => (subs.add(cb), () => subs.delete(cb)),
    () => status,
    () => "idle" as const,
  );
}

let session: { client: SupabaseClient; userId: string } | null = null;
let timer: ReturnType<typeof setTimeout> | null = null;
let unhook: (() => void) | null = null;

function pending(): SyncedKey[] {
  const p = readLocal(PENDING);
  return Array.isArray(p) ? p.filter(isSyncedKey) : [];
}

function localValues(): Partial<Record<SyncedKey, unknown>> {
  const out: Partial<Record<SyncedKey, unknown>> = {};
  for (const k of SYNCED_KEYS) {
    const v = readLocal(k);
    if (v !== undefined) out[k] = v;
  }
  return out;
}

async function fetchRemote(c: SupabaseClient): Promise<Partial<Record<SyncedKey, unknown>>> {
  const { data, error } = await c.from("user_state").select("key, value");
  if (error) throw error;
  const out: Partial<Record<SyncedKey, unknown>> = {};
  for (const row of data ?? []) if (isSyncedKey(row.key)) out[row.key] = row.value;
  return out;
}

async function upsert(c: SupabaseClient, userId: string, keys: SyncedKey[]): Promise<void> {
  const rows = keys.map((key) => ({ user_id: userId, key, value: readLocal(key) ?? null }));
  const present = rows.filter((r) => r.value !== null);
  const gone = rows.filter((r) => r.value === null).map((r) => r.key);
  if (present.length) {
    const { error } = await c.from("user_state").upsert(
      present.map((r) => ({ ...r, updated_at: new Date().toISOString() })),
      { onConflict: "user_id,key" },
    );
    if (error) throw error;
  }
  if (gone.length) {
    const { error } = await c.from("user_state").delete().in("key", gone);
    if (error) throw error;
  }
}

/** Save pending keys now. Keys changed again while saving stay pending for the next flush. */
async function flush(): Promise<void> {
  if (timer) clearTimeout(timer);
  timer = null;
  const s = session;
  const keys = pending();
  if (!s || !keys.length) return;
  const snapshot = JSON.stringify(keys.map((k) => readLocal(k)));
  setStatus("syncing");
  try {
    await upsert(s.client, s.userId, keys);
    if (session !== s) return;
    const changed = JSON.stringify(keys.map((k) => readLocal(k))) !== snapshot;
    if (!changed) writeLocal({ [PENDING]: pending().filter((k) => !keys.includes(k)) });
    setStatus("saved");
    if (changed) schedule();
  } catch {
    setStatus("offline");
  }
}

function schedule() {
  if (timer) clearTimeout(timer);
  timer = setTimeout(flush, 500);
}

function markPending(keys: SyncedKey[]) {
  writeLocal({ [PENDING]: [...new Set([...pending(), ...keys])] });
}

/** Pull the account's state into this browser (merging on the first sign-in here). */
async function pull(): Promise<void> {
  const s = session;
  if (!s) return;
  setStatus("syncing");
  try {
    if (readLocal(OWNER) === s.userId) {
      await flush();
      const remote = await fetchRemote(s.client);
      if (session !== s) return;
      // Keys still pending (a failed save) keep the local value; everything else follows the account.
      const keep = new Set(pending());
      const values: Record<string, unknown> = {};
      for (const k of SYNCED_KEYS) if (!keep.has(k)) values[k] = remote[k];
      writeLocal(values);
    } else {
      const remote = await fetchRemote(s.client);
      if (session !== s) return;
      // Another account's leftovers (signed out without clearing, e.g. storage was blocked) are not merged.
      const local = readLocal(OWNER) == null ? localValues() : {};
      const { values, push } = mergeAll(local, remote);
      const cleared = Object.fromEntries(SYNCED_KEYS.map((k) => [k, values[k]]));
      writeLocal({ ...cleared, [OWNER]: s.userId });
      markPending(push);
      await flush();
    }
    setStatus("saved");
  } catch {
    setStatus("offline");
  }
}

const onVisible = () => document.visibilityState === "visible" && void pull();
const onOnline = () => void pull();

/** Start syncing for this user. Safe to call again with the same user. */
export function startSync(client: SupabaseClient, userId: string): void {
  if (session?.userId === userId) return;
  stopSync();
  session = { client, userId };
  unhook = onLocalWrite((key) => {
    if (!isSyncedKey(key) || !session) return;
    markPending([key]);
    schedule();
  });
  document.addEventListener("visibilitychange", onVisible);
  window.addEventListener("online", onOnline);
  void pull();
}

function stopSync() {
  unhook?.();
  unhook = null;
  session = null;
  if (timer) clearTimeout(timer);
  timer = null;
  document.removeEventListener("visibilitychange", onVisible);
  window.removeEventListener("online", onOnline);
  setStatus("idle");
}

/** Save what's pending, stop syncing, and clear this reader's state from the browser. */
export async function endSync(): Promise<void> {
  await flush().catch(() => {});
  stopSync();
  writeLocal(Object.fromEntries([...SYNCED_KEYS, OWNER, PENDING].map((k) => [k, undefined])));
}
