"use client";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { authClient, avatarUrl, displayName, signOut, useAccount } from "@/lib/account";
import { endSync, startSync, useSyncStatus, type SyncStatus } from "@/lib/sync";
import { AccountSheet, SIGNING_IN } from "./AccountSheet";

const STATUS: Record<SyncStatus, string> = {
  idle: "",
  syncing: "Saving…",
  saved: "Saved to your account",
  offline: "Offline. Changes save when you're back.",
};

/** Opens the sign-in sheet from anywhere (the welcome card, the interests sheet). */
export function openSignIn(reason?: string) {
  window.dispatchEvent(new CustomEvent("since:signin", { detail: reason }));
}

/**
 * The top bar's account control. Signed out: "Sign in". Signed in: the reader's name and a small menu.
 * It also keeps the reader's saved state in step with their account (lib/sync.ts).
 */
export function AccountButton() {
  const account = useAccount();
  const sync = useSyncStatus();
  const [sheet, setSheet] = useState<{ reason?: string } | null>(null);
  const [menu, setMenu] = useState(false);
  const [toast, setToast] = useState("");
  const [unsaved, setUnsaved] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const userId = account.status === "signed-in" ? account.user.id : null;
  const wasSignedIn = useRef(false);
  useEffect(() => {
    const c = authClient();
    if (userId && c) {
      wasSignedIn.current = true;
      startSync(c, userId);
    } else if (!userId && wasSignedIn.current && account.status === "signed-out") {
      // Signed out in another tab: clear this one too.
      wasSignedIn.current = false;
      void endSync();
    }
  }, [userId, account.status]);

  // Close the sheet once sign-in completes in this tab (after an email link), and greet after a redirect.
  useEffect(() => {
    if (account.status !== "signed-in") return;
    let greeted = false;
    try {
      greeted = !!sessionStorage.getItem(SIGNING_IN);
      sessionStorage.removeItem(SIGNING_IN);
    } catch {}
    const name = displayName(account.user);
    // Deferred: the auth store changed outside React, so update after this commit.
    queueMicrotask(() => {
      setSheet(null);
      if (greeted) setToast(`Welcome, ${name}. Your picks now follow you to every device.`);
    });
  }, [account]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    const open = (e: Event) => setSheet({ reason: (e as CustomEvent<string | undefined>).detail });
    window.addEventListener("since:signin", open);
    return () => window.removeEventListener("since:signin", open);
  }, []);

  useEffect(() => {
    if (!menu) return;
    const off = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !menuRef.current?.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("mousedown", off);
    document.addEventListener("keydown", off);
    return () => {
      document.removeEventListener("mousedown", off);
      document.removeEventListener("keydown", off);
    };
  }, [menu]);

  const error = account.status === "signed-out" ? account.error : undefined;
  useEffect(() => {
    if (error) queueMicrotask(() => setToast(`Sign-in didn't finish: ${error}`));
  }, [error]);

  const portal = (node: React.ReactNode) => createPortal(node, document.body);

  return (
    <div ref={menuRef} className="relative shrink-0">
      {account.status === "loading" && <div className="h-7 w-16 rounded-full bg-card2" aria-hidden />}
      {account.status === "signed-out" && (
        <button onClick={() => setSheet({})} className="h-7 rounded-full border border-line2 px-3 text-[13px] font-semibold hover:border-ink2">
          Sign in
        </button>
      )}
      {account.status === "signed-in" && (
        <button
          onClick={() => setMenu((m) => !m)}
          aria-expanded={menu}
          aria-haspopup="menu"
          aria-label={`Account: ${displayName(account.user)}`}
          className="flex h-7 items-center gap-1.5 rounded-full border border-line2 pl-0.5 pr-2.5 text-[13px] font-semibold hover:border-ink2"
        >
          <Avatar url={avatarUrl(account.user)} name={displayName(account.user)} />
          <b className="max-w-[9rem] truncate font-semibold">{displayName(account.user)}</b>
        </button>
      )}
      {menu && account.status === "signed-in" && (
        <div role="menu" className="card fade-in absolute right-0 top-9 z-40 w-64 p-3 text-[13px] shadow-lg">
          <div className="truncate font-semibold text-ink">{account.user.user_metadata?.full_name || displayName(account.user)}</div>
          <div className="truncate text-muted">{account.user.email}</div>
          <div className="mt-2 flex items-center gap-1.5 text-xs text-muted" aria-live="polite">
            <i className={`inline-block size-1.5 rounded-full ${sync === "offline" ? "bg-amber" : "bg-green"}`} aria-hidden />
            {STATUS[sync] || "Connected"}
          </div>
          {unsaved && (
            <p role="alert" className="mt-3 text-xs text-amber">
              Some changes haven&apos;t reached your account yet (you seem to be offline). Signing out now loses them.
            </p>
          )}
          <button
            role="menuitem"
            className="mt-3 h-9 w-full rounded-lg border border-line2 font-semibold hover:border-ink2"
            onClick={async () => {
              if (!(await endSync(unsaved))) return setUnsaved(true);
              setUnsaved(false);
              setMenu(false);
              await signOut();
              setToast("Signed out. Your picks stay safe in your account.");
            }}
          >
            {unsaved ? "Sign out anyway" : "Sign out"}
          </button>
        </div>
      )}
      {sheet && portal(<AccountSheet reason={sheet.reason} onClose={() => setSheet(null)} />)}
      {toast &&
        portal(
          <div role="status" className="fade-in fixed bottom-5 left-1/2 z-50 w-[min(92vw,26rem)] -translate-x-1/2 rounded-lg bg-ink px-4 py-3 text-center text-sm text-white shadow-lg">
            {toast}
          </div>,
        )}
    </div>
  );
}

function Avatar({ url, name }: { url: string | null; name: string }) {
  if (url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={url} alt="" width={24} height={24} className="size-6 rounded-full" referrerPolicy="no-referrer" />;
  }
  return (
    <i aria-hidden className="flex size-6 items-center justify-center rounded-full bg-blue text-[11px] font-bold not-italic text-white">
      {name[0]?.toUpperCase()}
    </i>
  );
}

/** Where the reader's picks are kept, with a sign-in link when that is only this browser. */
export function SavedWhere({ className = "" }: { className?: string }) {
  const account = useAccount();
  if (account.status === "loading") return <span className={className}>&nbsp;</span>;
  if (account.status === "signed-in") return <span className={className}>Saved to your account</span>;
  return (
    <span className={className}>
      Saved in this browser ·{" "}
      <button
        type="button"
        className="font-semibold text-blue underline-offset-2 hover:underline"
        onClick={() => openSignIn("Sign in to keep your picks on every device. It takes one click.")}
      >
        Sign in to keep them everywhere
      </button>
    </span>
  );
}
