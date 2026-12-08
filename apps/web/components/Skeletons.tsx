export function RadarSkeleton() {
  return (
    <div className="mx-auto max-w-[1280px] px-4 pt-4 md:px-8" aria-busy>
      <div className="skeleton h-[112px]" />
      <div className="mt-4 flex gap-2">{Array.from({ length: 7 }, (_, i) => <div key={i} className="skeleton h-8 w-20 rounded-full" />)}</div>
      <div className="mt-4 flex gap-5">
        <div className="flex flex-1 flex-col gap-2.5">{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton h-[74px]" />)}</div>
        <div className="hidden w-[340px] flex-col gap-2.5 lg:flex">{Array.from({ length: 3 }, (_, i) => <div key={i} className="skeleton h-[124px]" />)}</div>
      </div>
    </div>
  );
}

export function PanelSkeleton() {
  return (
    <div className="flex flex-col gap-4 p-8" aria-busy>
      <div className="skeleton h-8 w-2/3" />
      <div className="skeleton h-4 w-1/3" />
      <div className="skeleton h-32" />
      <div className="skeleton h-24" />
      <div className="skeleton h-48" />
    </div>
  );
}
