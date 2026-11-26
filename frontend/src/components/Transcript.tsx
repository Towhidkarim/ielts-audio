import type { Pause, Word } from '../api/types'
import { cx } from './ui'

const wordStyle: Record<Word['kind'], string> = {
  word: 'text-slate-800',
  filler: 'rounded bg-amber-100 px-1 text-amber-800 font-medium',
  cutoff: 'rounded bg-rose-100 px-1 text-rose-700 font-medium',
  event: 'rounded bg-slate-100 px-1 text-slate-500 italic',
}

function fillerLabel(w: Word) {
  return w.kind === 'filler' || w.kind === 'event' ? w.text.replace(/[[\]]/g, '').toLowerCase() : w.text
}

function PauseMark({ p }: { p: Pause }) {
  const mid = p.kind === 'mid_clause'
  const long = p.duration >= 1
  return (
    <span
      title={`${mid ? 'Mid-sentence' : 'Between sentences/clauses'} pause · ${p.start.toFixed(2)}–${p.end.toFixed(2)} s`}
      className={cx(
        'mx-0.5 inline-flex items-center rounded-md px-1.5 text-xs font-semibold tabular align-middle',
        !mid && 'bg-slate-100 text-slate-500',
        mid && !long && 'bg-orange-100 text-orange-700',
        mid && long && 'bg-rose-100 text-rose-700',
      )}
    >
      {p.duration.toFixed(1)}s
    </span>
  )
}

export function Transcript({ words, pauses }: { words: Word[]; pauses: Pause[] }) {
  const byWord = new Map(pauses.map((p) => [p.before_word, p]))
  if (!words.length) return <p className="text-slate-500 italic">No speech detected.</p>
  return (
    <div>
      <p className="text-lg leading-9">
        {words.map((w, i) => (
          <span key={i}>
            {byWord.has(i) && <PauseMark p={byWord.get(i)!} />}
            <span
              title={`${w.start.toFixed(2)}–${w.end.toFixed(2)} s${w.prob != null ? ` · confidence ${(w.prob * 100).toFixed(0)}%` : ''}`}
              className={wordStyle[w.kind]}
            >
              {fillerLabel(w)}
            </span>{' '}
          </span>
        ))}
      </p>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
        <Legend className="bg-amber-100" label="filler" />
        <Legend className="bg-rose-100" label="cut-off word" />
        <Legend className="bg-slate-100" label="pause between sentences" />
        <Legend className="bg-orange-100" label="mid-sentence pause" />
        <Legend className="bg-rose-100" label="mid-sentence pause ≥ 1 s" />
      </div>
    </div>
  )
}

function Legend({ className, label }: { className: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cx('inline-block size-2.5 rounded-sm', className)} />
      {label}
    </span>
  )
}
