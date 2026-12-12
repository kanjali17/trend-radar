"use client";
import { useEffect, useRef, useState } from "react";
import { sendEmailLink, signInMethods, signInWith, verifyEmailCode, type Methods, type Provider } from "@/lib/account";

const RESEND_S = 60;
export const SIGNING_IN = "since.signingIn"; // sessionStorage: a sign-in redirect is under way

function GitHubMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" aria-hidden fill="currentColor">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
    </svg>
  );
}
function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden>
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}

const btn =
  "flex h-11 w-full items-center justify-center gap-2.5 rounded-lg border border-line2 bg-card text-sm font-semibold text-ink hover:border-ink2 disabled:opacity-50";

/** Sign-in dialog: GitHub, Google and email, showing only the methods the project has turned on. */
export function AccountSheet({ onClose, reason }: { onClose: () => void; reason?: string }) {
  const [methods, setMethods] = useState<Methods | null>(null);
  const [busy, setBusy] = useState<Provider | "email" | "code" | null>(null);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [code, setCode] = useState("");
  const [showCode, setShowCode] = useState(false);
  const [wait, setWait] = useState(0);
  const first = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    let live = true;
    signInMethods().then((m) => live && setMethods(m));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    first.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, []);

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function oauth(p: Provider) {
    setBusy(p);
    setError("");
    try {
      sessionStorage.setItem(SIGNING_IN, "1");
    } catch {}
    const err = await signInWith(p); // on success the browser leaves for the provider
    if (err) {
      setError(err);
      setBusy(null);
    }
  }

  async function sendLink(e?: React.FormEvent) {
    e?.preventDefault();
    const to = (sentTo || email).trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(to)) return setError("Enter a full email address, like you@example.com.");
    setBusy("email");
    setError("");
    try {
      sessionStorage.setItem(SIGNING_IN, "1");
    } catch {}
    const err = await sendEmailLink(to);
    setBusy(null);
    if (err) return setError(/rate|seconds/i.test(err) ? "Too many emails just now. Wait a minute and try again." : err);
    setSentTo(to);
    setWait(RESEND_S);
  }

  async function submitCode(e: React.FormEvent) {
    e.preventDefault();
    setBusy("code");
    setError("");
    const err = await verifyEmailCode(sentTo, code.trim());
    setBusy(null);
    if (err) setError(/expired|invalid/i.test(err) ? "That code didn't work. Check the latest email, or send a new one." : err);
    else onClose();
  }

  const none = methods && !methods.github && !methods.google && !methods.email;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div
        ref={first}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="signin-title"
        className="card fade-in w-full max-w-sm rounded-b-none p-6 outline-none md:rounded-b-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <h2 id="signin-title" className="text-lg font-bold">
            {sentTo ? "Check your email" : "Sign in to Since"}
          </h2>
          <button onClick={onClose} className="-mr-1 -mt-1 p-1 text-muted hover:text-ink" aria-label="Close">
            ✕
          </button>
        </div>

        {!sentTo ? (
          <>
            <p className="mt-1 text-sm text-muted">
              {reason ?? "Keep your interests, follows, saved stories and concepts on every device."}
            </p>
            <div className="mt-5 space-y-2.5">
              {!methods &&
                [0, 1].map((i) => <div key={i} className="h-11 w-full animate-pulse rounded-lg bg-card2" />)}
              {methods?.github && (
                <button className={btn} disabled={!!busy} onClick={() => oauth("github")}>
                  <GitHubMark /> {busy === "github" ? "Opening GitHub…" : "Continue with GitHub"}
                </button>
              )}
              {methods?.google && (
                <button className={btn} disabled={!!busy} onClick={() => oauth("google")}>
                  <GoogleMark /> {busy === "google" ? "Opening Google…" : "Continue with Google"}
                </button>
              )}
            </div>
            {methods?.email && (
              <>
                {(methods.github || methods.google) && (
                  <div className="my-4 flex items-center gap-3 text-[11px] uppercase tracking-wide text-faint">
                    <div className="h-px flex-1 bg-line" /> or <div className="h-px flex-1 bg-line" />
                  </div>
                )}
                <form onSubmit={sendLink} className="space-y-2.5" noValidate>
                  <label htmlFor="signin-email" className="sr-only">
                    Email
                  </label>
                  <input
                    id="signin-email"
                    type="email"
                    autoComplete="email"
                    inputMode="email"
                    placeholder="you@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="h-11 w-full rounded-lg border border-line2 bg-card px-3 text-sm text-ink placeholder:text-faint focus:border-blue focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={!!busy || !email.trim()}
                    className="h-11 w-full rounded-lg bg-blue text-sm font-semibold text-white disabled:opacity-50"
                  >
                    {busy === "email" ? "Sending…" : "Email me a sign-in link"}
                  </button>
                </form>
              </>
            )}
            {none && (
              <p className="mt-2 rounded-lg bg-card2 p-3 text-sm text-ink2">
                Sign-in opens soon. Until then, everything you pick is saved in this browser.
              </p>
            )}
          </>
        ) : (
          <>
            <p className="mt-1 text-sm text-muted">
              We sent a sign-in link to <b className="text-ink">{sentTo}</b>. Open it on this device and you&apos;re in.
            </p>
            {!showCode ? (
              <button className="mt-4 text-[13px] font-semibold text-blue" onClick={() => setShowCode(true)}>
                Got a 6-digit code instead?
              </button>
            ) : (
            <form onSubmit={submitCode} className="mt-5 space-y-2.5">
              <label htmlFor="signin-code" className="text-[13px] text-ink2">
                Or enter the code from the email
              </label>
              <input
                id="signin-code"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]*"
                maxLength={10}
                placeholder="123456"
                autoFocus
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                className="h-11 w-full rounded-lg border border-line2 bg-card px-3 font-mono text-lg tracking-[0.3em] text-ink placeholder:text-faint focus:border-blue focus:outline-none"
              />
              <button
                type="submit"
                disabled={!!busy || code.length < 6}
                className="h-11 w-full rounded-lg bg-blue text-sm font-semibold text-white disabled:opacity-50"
              >
                {busy === "code" ? "Checking…" : "Sign in"}
              </button>
            </form>
            )}
            <div className="mt-4 flex items-center justify-between text-[13px]">
              <button
                className="text-muted hover:text-ink"
                onClick={() => {
                  setSentTo("");
                  setCode("");
                  setShowCode(false);
                  setError("");
                }}
              >
                Use a different email
              </button>
              <button className="text-blue disabled:text-faint" disabled={wait > 0 || !!busy} onClick={() => sendLink()}>
                {wait > 0 ? `Resend in ${wait}s` : "Resend email"}
              </button>
            </div>
          </>
        )}

        <p role="alert" aria-live="assertive" className={error ? "mt-3 text-sm text-red" : "sr-only"}>
          {error}
        </p>
        <p className="mt-5 text-center text-[11px] leading-relaxed text-faint">
          Picks you made in this browser move to your account. We keep only your picks and which stories you have
          seen, for &ldquo;what changed&rdquo;. No ads, no tracking, no marketing email.
        </p>
      </div>
    </div>
  );
}
