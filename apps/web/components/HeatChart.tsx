"use client";
import { heatColor } from "@/lib/format";
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export interface ChartEvent { t: string; label: string; url: string }

/** One tick per day (at most ~6), so the axis never repeats a date. */
function dayTicks(x0: number, x1: number): number[] {
  const day = 86_400_000;
  const first = Math.ceil(x0 / day) * day;
  const days = Math.max(1, Math.floor((x1 - first) / day) + 1);
  const step = Math.ceil(days / 6);
  const out: number[] = [];
  for (let t = first; t <= x1; t += step * day) out.push(t);
  return out.length ? out : [x0];
}

export function HeatChart({ points, events }: { points: { t: string; h: number }[]; events: ChartEvent[] }) {
  if (points.length < 2) {
    return <div className="flex h-40 items-center justify-center rounded-lg border border-dashed border-line text-xs text-muted">Heat history builds up with each 3-hourly run.</div>;
  }
  const data = points.map((p) => ({ x: new Date(p.t).getTime(), h: Math.round(p.h) }));
  const x0 = data[0].x, x1 = data[data.length - 1].x;
  const flat = data.every((d) => d.h === data[0].h);
  const dots = events
    .map((e) => ({ ...e, x: new Date(e.t).getTime() }))
    .filter((e) => e.x >= x0 && e.x <= x1)
    .map((e) => {
      const near = data.reduce((a, b) => (Math.abs(b.x - e.x) < Math.abs(a.x - e.x) ? b : a));
      return { ...e, h: near.h };
    });
  return (
    <div className="w-full">
      <div className="h-48 w-full">
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
          <defs>
            <linearGradient id="heatfill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="#ff8a3d" stopOpacity={0.35} />
              <stop offset="1" stopColor="#4f8cff" stopOpacity={0.02} />
            </linearGradient>
            <linearGradient id="heatline" x1="0" x2="1">
              <stop offset="0" stopColor="#4f8cff" />
              <stop offset="1" stopColor="#ff8a3d" />
            </linearGradient>
          </defs>
          <XAxis dataKey="x" type="number" domain={[x0, x1]} scale="time" ticks={dayTicks(x0, x1)} tick={{ fill: "#6f7ca0", fontSize: 11 }}
            tickFormatter={(v) => new Date(v).toLocaleDateString("en-US", { month: "short", day: "numeric" })} stroke="#1c2540" />
          <YAxis domain={[0, 100]} tick={{ fill: "#6f7ca0", fontSize: 11 }} stroke="#1c2540" />
          <Tooltip contentStyle={{ background: "#0d1426", border: "1px solid #24304f", borderRadius: 8, fontSize: 12 }}
            labelFormatter={(v) => new Date(Number(v)).toLocaleString()} formatter={(v) => [v, "Heat"]} />
          {/* A gradient stroke disappears on a perfectly flat line (zero-height bounding box), so use a solid colour then. */}
          <Area type="monotone" dataKey="h" stroke={flat ? heatColor(data[data.length - 1].h) : "url(#heatline)"} strokeWidth={2.5}
            fill="url(#heatfill)" isAnimationActive={false} dot={data.length < 6 ? { r: 3, fill: heatColor(data[data.length - 1].h), strokeWidth: 0 } : false} />
          {dots.map((d, i) => (
            <ReferenceDot key={i} x={d.x} y={d.h} r={5} fill="#ff8a3d" stroke="#0a0f1d" strokeWidth={2}
              onClick={() => window.open(d.url, "_blank", "noopener")} style={{ cursor: "pointer" }} />
          ))}
        </AreaChart>
      </ResponsiveContainer>
      </div>
      {dots.length > 0 && (
        <div className="mb-2 mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[11.5px] text-muted">
          {dots.map((d, i) => (
            <a key={i} href={d.url} target="_blank" rel="noopener noreferrer" className="hover:text-ink2">
              <span className="text-orange">●</span> {new Date(d.t).toLocaleDateString("en-US", { month: "short", day: "numeric" })} {d.label}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
