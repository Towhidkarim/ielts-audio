import type { Fluency } from '../api/types'
import { Stat } from './ui'

export function FluencyStats({ f }: { f: Fluency }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <Stat label="Speaking speed" value={`${Math.round(f.wpm)} wpm`} hint={`${Math.round(f.articulation_wpm)} wpm while speaking`} />
      <Stat
        label="Pauses"
        value={f.pause_count}
        hint={`${f.mid_clause_pauses} mid-sentence · ${f.long_pause_count} over 1 s`}
      />
      <Stat label="Fillers" value={f.n_fillers} hint={`${f.filler_rate.toFixed(1)} per 100 words`} />
      <Stat label="Repetitions" value={f.n_repetitions} hint={`${f.n_cutoffs} cut-off words`} />
      <Stat label="Words" value={f.n_words} hint={`in ${f.duration_s.toFixed(1)} s`} />
      <Stat label="Longest fluent run" value={`${f.longest_run_s.toFixed(1)} s`} />
      <Stat label="Time to start" value={`${f.response_delay_s.toFixed(1)} s`} />
      <Stat label="Total pause time" value={`${f.total_pause_s.toFixed(1)} s`} hint={`mean ${f.mean_pause_s.toFixed(2)} s`} />
    </div>
  )
}
