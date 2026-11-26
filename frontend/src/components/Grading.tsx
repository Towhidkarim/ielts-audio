import { useState } from 'react'
import { AlertTriangle, ArrowRight, Languages, Lightbulb, RotateCcw, Sparkles } from 'lucide-react'
import type { CriterionBand, CriterionFeedback, CriterionKey, Grading as GradingT, LanguageError } from '../api/types'
import { diffWords } from '../lib/diff'
import { Badge, Button, Spinner, cx } from './ui'

const CRITERIA: { key: CriterionKey; title: string }[] = [
  { key: 'fluency_coherence', title: 'Fluency & Coherence' },
  { key: 'lexical_resource', title: 'Lexical Resource' },
  { key: 'grammar', title: 'Grammatical Range & Accuracy' },
]

export const fmtBand = (b: number) => b.toFixed(1)
export const fmtRange = (lo: number, hi: number) => (lo === hi ? fmtBand(lo) : `${fmtBand(lo)}–${fmtBand(hi)}`)

export function bandTone(b: number) {
  if (b >= 7) return 'text-emerald-600'
  if (b >= 6) return 'text-brand-600'
  if (b >= 5) return 'text-amber-600'
  return 'text-rose-600'
}

export function GradingPending() {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-dashed border-slate-200 p-4 text-sm text-slate-500">
      <Spinner className="text-brand-500" />
      Grading your answer… the examiner model can take up to a minute.
    </div>
  )
}

export function GradingView({
  grading,
  learnerText,
  onRegrade,
  loadBangla,
}: {
  grading: GradingT
  learnerText: string
  onRegrade: () => void
  loadBangla: () => Promise<string>
}) {
  const [bangla, setBangla] = useState(false)
  const [bn, setBn] = useState<{ text?: string; loading?: boolean; error?: string }>({})

  const toggleBangla = () => {
    const open = !bangla
    setBangla(open)
    if (!open || bn.text || bn.loading) return
    const cached = grading.feedback?.bangla_summary
    if (cached) return setBn({ text: cached })
    setBn({ loading: true })
    loadBangla().then(
      (text) => setBn({ text }),
      (e: unknown) => setBn({ error: e instanceof Error ? e.message : String(e) }),
    )
  }

  if (grading.status === 'error' || grading.status === 'no_speech') {
    return (
      <div className="flex items-center justify-between gap-3 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">
        <span>{grading.status === 'no_speech' ? grading.message : `Grading failed: ${grading.message}`}</span>
        {grading.status === 'error' && (
          <Button size="sm" variant="secondary" onClick={onRegrade}>
            <RotateCcw className="size-4" /> Retry
          </Button>
        )}
      </div>
    )
  }
  const { bands, feedback: fb } = grading
  if (!bands || !fb) return null
  const tooShort = grading.status === 'too_short'

  return (
    <div className="space-y-6">
      {/* headline */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-gradient-to-br from-brand-50 to-white p-5 ring-1 ring-brand-100">
        <div className="flex items-center gap-4">
          <div className="text-center">
            <div className={cx('text-4xl font-bold tabular', tooShort ? 'text-slate-400' : bandTone(bands.overall.band))}>
              {tooShort ? '—' : fmtBand(bands.overall.band)}
            </div>
            <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">estimate</div>
          </div>
          <div>
            <p className="font-semibold text-slate-800">
              {tooShort ? 'Not enough speech for a reliable band' : `Likely range ${fmtRange(bands.overall.low, bands.overall.high)}`}
            </p>
            <p className="text-sm text-slate-500">
              {tooShort
                ? grading.message
                : `Based on ${bands.overall.criteria_scored} of ${bands.overall.criteria_total} criteria · pronunciation not assessed yet`}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone="amber">Experimental</Badge>
          <Button variant={bangla ? 'primary' : 'secondary'} size="sm" onClick={toggleBangla}>
            <Languages className="size-4" /> বাংলা
          </Button>
        </div>
      </div>

      {bangla && (
        <div className="rounded-xl bg-slate-50 p-4 text-[15px] leading-7 text-slate-700" lang="bn">
          {bn.loading && (
            <span className="inline-flex items-center gap-2 text-sm text-slate-500">
              <Spinner /> বাংলায় সারসংক্ষেপ তৈরি হচ্ছে…
            </span>
          )}
          {bn.error && <span className="text-sm text-rose-600">Couldn't make the Bangla summary: {bn.error}</span>}
          {bn.text}
        </div>
      )}

      {/* criteria */}
      <div className="grid gap-4 md:grid-cols-2">
        {CRITERIA.map(({ key, title }) => (
          <CriterionCard key={key} title={title} band={bands[key]} fb={fb[key]} muted={tooShort} />
        ))}
        <div className="rounded-2xl border border-dashed border-slate-200 p-5">
          <div className="flex items-start justify-between">
            <h4 className="font-semibold text-slate-800">Pronunciation</h4>
            <span className="text-2xl font-bold text-slate-300">—</span>
          </div>
          <p className="mt-2 text-sm text-slate-500">
            Sound-by-sound pronunciation scoring is the next module. It isn't included in the estimate yet.
          </p>
        </div>
      </div>

      {/* task */}
      <div className="flex items-start gap-3 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">
        <Lightbulb className="mt-0.5 size-4 shrink-0 text-amber-500" />
        <p>
          <span className="font-medium text-slate-800">
            {fb.task.on_topic ? 'On topic' : 'Off topic'} ·{' '}
            {{ minimal: 'needs more development', adequate: 'adequately developed', well_developed: 'well developed' }[fb.task.development]}
            .
          </span>{' '}
          {fb.task.note}
        </p>
      </div>

      {fb.errors.length > 0 && <Errors errors={fb.errors} />}

      {fb.lexical_resource.upgrades && fb.lexical_resource.upgrades.length > 0 && (
        <section>
          <h3 className="mb-2 text-sm font-semibold text-slate-500">Vocabulary upgrades</h3>
          <div className="flex flex-wrap gap-2">
            {fb.lexical_resource.upgrades.map((u, i) => (
              <span key={i} className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-sm ring-1 ring-slate-200">
                <span className="text-slate-500">{u.from}</span>
                <ArrowRight className="size-3.5 text-slate-300" />
                <span className="font-medium text-emerald-700">{u.to}</span>
              </span>
            ))}
          </div>
        </section>
      )}

      <Improved learnerText={learnerText} improved={fb.improved_answer} />

      {grading.judge && (
        <p className="flex items-center justify-between gap-2 text-xs text-slate-400">
          <span>
            {grading.judge.models.join(', ')} · {grading.judge.samples} samples
            {grading.judge.fallbacks ? ` (${grading.judge.fallbacks} via fallback)` : ''} · {grading.runtime_s?.toFixed(0)} s
          </span>
          <button onClick={onRegrade} className="inline-flex items-center gap-1 hover:text-slate-600">
            <RotateCcw className="size-3" /> Re-grade
          </button>
        </p>
      )}
    </div>
  )
}

function CriterionCard({ title, band, fb, muted }: { title: string; band: CriterionBand; fb: CriterionFeedback; muted: boolean }) {
  return (
    <div className="rounded-2xl bg-white p-5 ring-1 ring-slate-200">
      <div className="flex items-start justify-between gap-3">
        <h4 className="font-semibold text-slate-800">{title}</h4>
        <div className="text-right">
          <div className={cx('text-2xl font-bold tabular', muted ? 'text-slate-400' : bandTone(band.band))}>{fmtBand(band.band)}</div>
          <div className="whitespace-nowrap text-[11px] text-slate-400 tabular">{fmtRange(band.low, band.high)}</div>
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-600">{fb.summary}</p>
      {fb.evidence.length > 0 && (
        <ul className="mt-3 space-y-1">
          {fb.evidence.slice(0, 4).map((e, i) => (
            <li key={i} className="flex gap-2 text-xs text-slate-500">
              <span className="mt-1.5 size-1 shrink-0 rounded-full bg-slate-300" />
              <span>{e}</span>
            </li>
          ))}
        </ul>
      )}
      {band.rule_applied && band.rule_reasons && (
        <p className="mt-2 text-xs text-amber-700">Lowered by measured delivery: {band.rule_reasons.join(', ')}.</p>
      )}
      <div className="mt-3 flex gap-2 rounded-lg bg-brand-50/60 px-3 py-2 text-sm text-slate-700">
        <Sparkles className="mt-0.5 size-4 shrink-0 text-brand-500" />
        <span>{fb.tip}</span>
      </div>
    </div>
  )
}

function Errors({ errors }: { errors: LanguageError[] }) {
  return (
    <section>
      <h3 className="mb-2 text-sm font-semibold text-slate-500">Corrections</h3>
      <ul className="space-y-2">
        {errors.map((e, i) => (
          <li key={i} className="rounded-xl bg-white p-3 ring-1 ring-slate-200">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <AlertTriangle className="size-4 text-amber-500" />
              <span className="text-rose-600 line-through decoration-rose-300">{e.quote}</span>
              <ArrowRight className="size-3.5 text-slate-300" />
              <span className="font-medium text-emerald-700">{e.fix}</span>
              <Badge tone={e.category === 'grammar' ? 'brand' : 'amber'}>
                {e.category} · {e.type.replace(/_/g, ' ')}
              </Badge>
            </div>
            <p className="mt-1 pl-6 text-xs text-slate-500">{e.explanation}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Improved({ learnerText, improved }: { learnerText: string; improved: string }) {
  const tokens = diffWords(learnerText, improved)
  return (
    <section className="rounded-2xl bg-emerald-50/50 p-5 ring-1 ring-emerald-100">
      <h3 className="mb-1 text-sm font-semibold text-emerald-800">A stronger version of your answer</h3>
      <p className="mb-3 text-xs text-emerald-700/70">About one band higher, using your own ideas. Highlighted words are new.</p>
      <p className="leading-8 text-slate-800">
        {tokens.map((t, i) => (
          <span key={i}>
            <span className={t.added ? 'rounded bg-emerald-100 px-0.5 text-emerald-900' : undefined}>{t.text}</span>{' '}
          </span>
        ))}
      </p>
    </section>
  )
}
