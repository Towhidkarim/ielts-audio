/** Simple mic level bars; `level` in 0..1. */
export function LevelMeter({ level, active }: { level: number; active: boolean }) {
  const bars = 24
  return (
    <div className="flex h-10 items-center justify-center gap-1" aria-hidden>
      {Array.from({ length: bars }, (_, i) => {
        const centre = 1 - Math.abs(i - (bars - 1) / 2) / (bars / 2)
        const h = active ? Math.max(0.12, Math.min(1, level * (0.5 + centre))) : 0.12
        return (
          <span
            key={i}
            className={active ? 'w-1 rounded-full bg-rose-500/80 transition-[height] duration-75' : 'w-1 rounded-full bg-slate-300'}
            style={{ height: `${h * 100}%` }}
          />
        )
      })}
    </div>
  )
}
