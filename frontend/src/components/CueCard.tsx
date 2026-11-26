import type { CueCard as CueCardT } from '../api/types'

export function CueCard({ card }: { card: CueCardT }) {
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-6 text-left">
      <p className="text-lg font-semibold text-slate-800">{card.prompt}</p>
      <p className="mt-3 text-sm font-medium text-slate-600">You should say:</p>
      <ul className="mt-1.5 space-y-1 text-slate-700">
        {card.bullets.map((b) => (
          <li key={b} className="flex gap-2">
            <span className="mt-2 size-1.5 shrink-0 rounded-full bg-amber-500" />
            {b}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-slate-700">{card.final}</p>
    </div>
  )
}
