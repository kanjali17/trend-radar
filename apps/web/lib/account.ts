"use client";
import { createClient, type SupabaseClient, type User } from "@supabase/supabase-js";
import { useSyncExternalStore } from "react";

/**
 * Sign-in with Supabase Auth, entirely in the browser. Pages stay static: nothing here runs on the
 * server, and the read-only client in lib/supabase.ts never carries a session.
 *
 * Implicit flow, not PKCE: an emailed link then signs the reader in from any browser or device
 * (PKCE needs the browser that asked for the link, and mail apps often open links elsewhere).
 * The session arrives in the URL fragment, which never reaches a server, and is cleared at once.
 */
export type Provider = "github" | "google";
export type AccountState =
  | { status: "loading" }
  | { status: "signed-out"; error?: string }
  | { status: "signed-in"; user: User };

const URL_ = process.env.NEXT_PUBLIC_SUPABASE_URL;
const KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

let client: SupabaseClient | null = null;
/** The signed-in client (session in localStorage, PKCE). Null when env is missing or on the server. */
export function authClient(): SupabaseClient | null {
  if (typeof window === "undefined" || !URL_ || !KEY) return null;
  client ??= createClient(URL_, KEY, {
    auth: { flowType: "implicit", persistSession: true, detectSessionInUrl: true, storageKey: "since.auth" },
  });
  return client;
}

let state: AccountState = { status: "loading" };
const subs = new Set<() => void>();
let started = false;

function set(next: AccountState) {
  state = next;
  subs.forEach((s) => s());
}

/** A provider's own error from a failed redirect (?error_description=...), removed from the URL. */
function takeRedirectError(): string | undefined {
  const url = new URL(window.location.href);
  const hash = new URLSearchParams(url.hash.slice(1));
  const raw = url.searchParams.get("error_description") ?? hash.get("error_description");
  if (!raw) return undefined;
  const code = url.searchParams.get("error_code") ?? hash.get("error_code");
  const msg =
    code === "otp_expired"
      ? "that sign-in link has expired or was already used. Ask for a new one"
      : raw.replace(/\+/g, " ");
  for (const k of ["error", "error_code", "error_description"]) url.searchParams.delete(k);
  if (hash.has("error_description")) url.hash = "";
  window.history.replaceState(window.history.state, "", url.toString());
  return msg;
}

/** Arriving from an emailed link (possibly in another browser): greet the reader once signed in. */
function markLinkArrival() {
  if (!/[#&]access_token=/.test(window.location.hash)) return;
  try {
    sessionStorage.setItem("since.signingIn", "1"); // SIGNING_IN in components/AccountSheet.tsx
  } catch {}
}

/** Drop the bare "#" the auth client leaves after reading the session from the URL. */
function tidyUrl() {
  if (window.location.href.endsWith("#"))
    window.history.replaceState(window.history.state, "", window.location.href.slice(0, -1));
}

function start() {
  if (started) return;
  started = true;
  if (typeof window !== "undefined") markLinkArrival(); // before the client reads and clears the URL
  const c = authClient();
  if (!c) return set({ status: "signed-out" });
  let error = takeRedirectError(); // shown once, with the first signed-out state
  const signedOut = (): AccountState => {
    const out: AccountState = { status: "signed-out", error };
    error = undefined;
    return out;
  };
  c.auth.onAuthStateChange((_event, session) => {
    // Called synchronously inside the auth lock: never await auth calls here.
    tidyUrl();
    set(session?.user ? { status: "signed-in", user: session.user } : signedOut());
  });
  c.auth.getSession().then(({ data, error: e }) => {
    if (data.session?.user) set({ status: "signed-in", user: data.session.user });
    else if (state.status === "loading") {
      const out = signedOut();
      set(out.status === "signed-out" && !out.error && e ? { ...out, error: e.message } : out);
    }
  });
}

function subscribe(cb: () => void) {
  subs.add(cb);
  start();
  return () => subs.delete(cb);
}
const SERVER: AccountState = { status: "loading" };

/** Who is signed in. "loading" during SSR and until the stored session (or a sign-in redirect) is read. */
export function useAccount(): AccountState {
  return useSyncExternalStore(subscribe, () => state, () => SERVER);
}

/** Which sign-in methods the Supabase project has turned on, so the sheet never shows a dead button. */
export interface Methods {
  github: boolean;
  google: boolean;
  email: boolean;
}
let methods: Promise<Methods> | null = null;
export function signInMethods(): Promise<Methods> {
  methods ??= fetch(`${URL_}/auth/v1/settings`, { headers: { apikey: KEY ?? "" } })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then((s: { external?: Record<string, boolean>; disable_signup?: boolean }) => ({
      github: !!s.external?.github,
      google: !!s.external?.google,
      email: !!s.external?.email && !s.disable_signup,
    }))
    .catch(() => {
      methods = null; // try again next time the sheet opens
      return { github: false, google: false, email: false };
    });
  return methods;
}

/** Where a sign-in redirect returns: the page the reader was on, without old auth parameters. */
function returnUrl(): string {
  const url = new URL(window.location.href);
  for (const k of ["code", "error", "error_code", "error_description"]) url.searchParams.delete(k);
  url.hash = "";
  return url.toString();
}

export async function signInWith(provider: Provider): Promise<string | null> {
  const c = authClient();
  if (!c) return "Sign-in isn't set up on this site.";
  const { error } = await c.auth.signInWithOAuth({ provider, options: { redirectTo: returnUrl() } });
  return error?.message ?? null;
}

export async function sendEmailLink(email: string): Promise<string | null> {
  const c = authClient();
  if (!c) return "Sign-in isn't set up on this site.";
  const { error } = await c.auth.signInWithOtp({ email, options: { emailRedirectTo: returnUrl() } });
  return error?.message ?? null;
}

export async function signOut(): Promise<void> {
  await authClient()?.auth.signOut({ scope: "local" });
}

/** "Anjali", from the provider profile, else the part of the email before @. */
export function displayName(user: User): string {
  const m = user.user_metadata ?? {};
  const name = (m.full_name || m.name || m.user_name || user.email?.split("@")[0] || "You") as string;
  return name.split(" ")[0];
}

export function avatarUrl(user: User): string | null {
  const url = user.user_metadata?.avatar_url;
  return typeof url === "string" && url.startsWith("https://") ? url : null;
}
