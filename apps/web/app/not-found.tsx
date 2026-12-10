import Link from "next/link";
import { Shell } from "@/components/Shell";

export default function NotFound() {
  return (
    <Shell>
      <div className="mx-auto max-w-md px-6 py-24 text-center">
        <h1 className="text-xl font-bold">Not on the radar</h1>
        <p className="mt-2 text-sm text-muted">This trend or post doesn&apos;t exist, or it hasn&apos;t picked up a second source yet.</p>
        <Link href="/" className="mt-4 inline-block text-sm text-blue">Back to the radar →</Link>
      </div>
    </Shell>
  );
}
