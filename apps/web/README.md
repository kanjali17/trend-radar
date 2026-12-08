# Trend Radar web app

Next.js (App Router, Cache Components) + Tailwind. Reads Supabase with the public anon/publishable key through RLS read-only policies. It never calls paid APIs.

```bash
cp .env.example .env.local   # NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY
npm install
npm run dev
```

Deployed on Vercel with Root Directory `apps/web`.
