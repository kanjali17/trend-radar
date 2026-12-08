import { Suspense } from "react";
import { TopBar } from "./TopBar";
import { getLastUpdated } from "@/lib/data";

async function Bar() {
  const last = await getLastUpdated();
  return <TopBar lastUpdated={last} />;
}

export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Suspense fallback={<div className="h-14 border-b border-line" />}><Bar /></Suspense>
      <main className="flex-1">{children}</main>
    </>
  );
}

export function NotConfigured() {
  return (
    <div className="mx-auto max-w-xl px-6 py-24 text-center">
      <h1 className="text-xl font-bold">Database not connected</h1>
      <p className="mt-2 text-sm text-muted">Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to show live trends.</p>
    </div>
  );
}
