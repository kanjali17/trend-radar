# Reader accounts

Readers can sign in to keep their picks on every device. Signing in is optional: signed out, the app works as before and keeps picks in the browser.

## How it works

| Piece | File |
|---|---|
| Table `user_state (user_id, key, value)`, row level security: a reader reaches only their own rows | `db/migrations/0013_user_state.sql`, applied by the trends job |
| Sign-in (GitHub, Google, email link or code), session in the browser | `apps/web/lib/account.ts`, `components/AccountSheet.tsx` |
| Account button, menu and "saved where" hint | `apps/web/components/Account.tsx` |
| Sync between localStorage and `user_state` | `apps/web/lib/sync.ts` |
| Merge rules for the first sign-in on a browser | `apps/web/lib/merge.ts` (tests in `merge.test.mjs`) |

Synced keys: `tr.interests`, `tr.follows`, `tr.concepts`, `tr.visit`, `tr.seen`, `tr.onboarded`, `tr.signalRead`, `tr.caughtUp`, `tr.companies`, `tr.savedStories`, `tr.recallTopics`, `tr.stack`. A new key that should follow the reader goes in `SYNCED_KEYS` in `lib/merge.ts`, with a merge rule.

Recall stays private: only the labels a reader accepts (for example `python`) are stored, never Recall history.

## Setup in the Supabase dashboard (owner)

1. **Authentication → URL Configuration.** Site URL: `https://trend-radar-indol.vercel.app`. Redirect URLs: `https://trend-radar-indol.vercel.app/**`, your Vercel preview domain with `/**` (for example `https://*-<team>.vercel.app/**`) and `http://localhost:3000/**`.
2. **GitHub.** On GitHub, Settings → Developer settings → OAuth Apps → New OAuth App. Homepage URL: the site URL. Authorization callback URL: `https://<project-ref>.supabase.co/auth/v1/callback` (shown on the Supabase GitHub provider page). Paste the client ID and a new client secret into Supabase → Authentication → Sign In / Providers → GitHub, and turn it on.
3. **Google (optional).** Google Cloud console → APIs & Services → Credentials → OAuth client ID (Web). Authorized redirect URI: the same Supabase callback URL. Paste the ID and secret into the Google provider in Supabase.
4. **Email (optional).** Supabase's built-in sender only delivers to members of the Supabase organization. To let anyone sign in by email, add a custom SMTP sender (Authentication → Emails → SMTP Settings; Resend's free tier works). Then add `{{ .Token }}` to the Magic Link template so the email also carries a 6-digit code for phones and in-app browsers.

The sign-in sheet shows only the providers that are turned on, so each step can be done later without breaking the site.

## Testing locally

`supabase start` gives a local Auth server and a mail catcher. Run `scripts/migrate.py` against its database URL, point `apps/web/.env.local` at its API URL and publishable key, and sign in by email: the link and code arrive in Mailpit at http://127.0.0.1:54324.
