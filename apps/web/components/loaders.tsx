import { notFound } from "next/navigation";
import { TrendDetail } from "./TrendDetail";
import { BreakoutDetailView } from "./BreakoutDetail";
import { getBreakout, getTopic } from "@/lib/data";

export async function TrendLoader({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const d = await getTopic(decodeURIComponent(slug));
  if (!d) notFound();
  return <TrendDetail d={d} />;
}

export async function BreakoutLoader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const n = Number(id);
  if (!Number.isInteger(n)) notFound();
  const d = await getBreakout(n);
  if (!d) notFound();
  return <BreakoutDetailView d={d} />;
}
