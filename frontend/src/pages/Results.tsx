import { useEffect, useState } from 'react'
import { ArrowLeft, ChevronLeft, ChevronRight, RotateCcw } from 'lucide-react'
import { api } from '../api/client'
import type { AnswerResponse, AnswerStatus, TestDetail } from '../api/types'
import { AnswerPlayer } from '../components/AnswerPlayer'
import { CueCard } from '../components/CueCard'
import { FluencyStats } from '../components/FluencyStats'
import { GradingPending, GradingView, bandTone, fmtBand, fmtRange } from '../components/Grading'
import { Layout } from '../components/Layout'
import { Transcript } from '../components/Transcript'
import { Badge, Button, Card, Spinner, Stat, StatusPill, cx } from '../components/ui'
import { usePolling } from '../hooks/usePolling'
import { fmtDate } from '../lib/format'
import { navigate } from '../lib/router'

const busy = (s: AnswerStatus) => s === 'queued' || s === 'processing' || s === 'grading'
const pending = (d: TestDetail) => d.answers.some((a) => busy(a.status))

export function Results({ testId, index }: { testId: string; index?: number }) {
  const { data: detail, error } = usePolling(`test:${testId}`, () => api.test(testId), pending, 2000)
  const [loaded, setLoaded] = useState<Record<number, AnswerResponse>>({})

  const answered = detail?.answers.filter((a) => a.status !== 'missing') ?? []
  const selected = index ?? answered[0]?.index ?? 0
  const doneKey = detail?.answers.filter((a) => a.status === 'done').map((a) => a.index).join(',') ?? ''

  // load every fully finished answer once (for the overview)
  useEffect(() => {
    if (!doneKey) return
    for (const i of doneKey.split(',').map(Number)) {
      if (loaded[i]?.state.status === 'done') continue
      api.answer(testId, i).then((r) => setLoaded((m) => ({ ...m, [i]: r })))
    }
  }, [doneKey, testId, loaded])

  if (error && !detail) return <Layout><div className="rounded-xl bg-rose-50 px-4 py-3 text-rose-700">{error}</div></Layout>
  if (!detail) return <Layout><div className="grid place-items-center py-24"><Spinner className="size-6" /></div></Layout>

  const { test, answers } = detail
  const go = (i: number) => navigate({ name: 'results', id: testId, index: i })
  const pos = answered.findIndex((a) => a.index === selected)

  return (
    <Layout
      right={
        <Button variant="ghost" size="sm" onClick={() => navigate({ name: 'home' })}>
          <ArrowLeft className="size-4" /> Home
        </Button>
      }
    >
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            {test.mode === 'full' ? 'Mock test results' : `Practice · ${test.items[0].topic}`}
          </h1>
          <p className="text-sm text-slate-500">{fmtDate(test.created)}</p>
        </div>
        {pending(detail) && (
          <span className="inline-flex items-center gap-2 text-sm text-brand-700">
            <Spinner /> Analysing your answers…
          </span>
        )}
      </div>

      {test.mode === 'full' && <Overview answers={Object.values(loaded)} answered={answered.length} total={test.items.length} />}

      {answered.length === 0 ? (
        <Card className="p-10 text-center text-slate-500">No answers were recorded in this session.</Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <Card className="h-fit p-2">
            <ul>
              {test.items.map((it) => {
                const st = answers[it.index]
                return (
                  <li key={it.index}>
                    <button
                      disabled={st.status === 'missing'}
                      onClick={() => go(it.index)}
                      className={cx(
                        'w-full rounded-xl px-3 py-2.5 text-left transition-colors disabled:opacity-40',
                        it.index === selected ? 'bg-brand-50' : 'hover:bg-slate-50',
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-400">
                          P{it.part} · Q{it.index + 1}
                        </span>
                        <StatusPill status={st.status} />
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-sm text-slate-700">{it.text}</p>
                    </button>
                  </li>
                )
              })}
            </ul>
          </Card>

          <div className="space-y-4">
            <AnswerView detail={detail} index={selected} />
            {answered.length > 1 && (
              <div className="flex justify-between">
                <Button variant="secondary" size="sm" disabled={pos <= 0} onClick={() => go(answered[pos - 1].index)}>
                  <ChevronLeft className="size-4" /> Previous
                </Button>
                <Button variant="secondary" size="sm" disabled={pos >= answered.length - 1} onClick={() => go(answered[pos + 1].index)}>
                  Next <ChevronRight className="size-4" />
                </Button>
              </div>
            )}
          </div>
        </div>
      )}
    </Layout>
  )
}

const half = (x: number) => Math.round(x * 2) / 2

/** Test-level estimate: word-weighted mean of the graded answers' bands per criterion. */
function testEstimate(answers: AnswerResponse[]) {
  const graded = answers.filter((a) => a.grading?.status === 'graded' && a.grading.bands && a.result)
  if (!graded.length) return null
  const keys = ['fluency_coherence', 'lexical_resource', 'grammar'] as const
  const weight = (a: AnswerResponse) => Math.max(a.result!.fluency.n_words, 1)
  const total = graded.reduce((s, a) => s + weight(a), 0)
  const per = Object.fromEntries(
    keys.map((k) => [k, half(graded.reduce((s, a) => s + a.grading!.bands![k].band * weight(a), 0) / total)]),
  ) as Record<(typeof keys)[number], number>
  const overall = (per.fluency_coherence + per.lexical_resource + per.grammar) / 3
  return { per, overall: half(overall), low: half(overall - 0.5), high: half(overall + 0.5), n: graded.length }
}

function Overview({ answers, answered, total }: { answers: AnswerResponse[]; answered: number; total: number }) {
  const results = answers.filter((a) => a.result).map((a) => a.result!)
  if (!results.length) return null
  const est = testEstimate(answers)
  const f = results.map((r) => r.fluency)
  const words = f.reduce((s, x) => s + x.n_words, 0)
  const time = f.reduce((s, x) => s + x.duration_s, 0)
  const fillers = f.reduce((s, x) => s + x.n_fillers, 0)
  const longP = f.reduce((s, x) => s + x.long_pause_count, 0)
  const midP = f.reduce((s, x) => s + x.mid_clause_pauses, 0)
  return (
    <Card className="mb-6 p-6">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="font-semibold text-slate-900">Overview</h2>
        <span className="text-sm text-slate-500 tabular">
          {results.length}/{answered} done · {answered}/{total} answered
        </span>
      </div>
      {est && (
        <div className="mb-4 flex flex-wrap items-center gap-x-8 gap-y-3 rounded-xl bg-gradient-to-br from-brand-50 to-white p-4 ring-1 ring-brand-100">
          <div className="flex items-center gap-3">
            <span className={cx('text-4xl font-bold tabular', bandTone(est.overall))}>{fmtBand(est.overall)}</span>
            <div>
              <p className="text-sm font-semibold text-slate-800">Estimated band {fmtRange(est.low, est.high)}</p>
              <p className="text-xs text-slate-500">
                from {est.n} graded answer{est.n > 1 ? 's' : ''} · 3 of 4 criteria
              </p>
            </div>
          </div>
          <div className="flex gap-6 text-sm">
            <span>Fluency <b className="tabular">{fmtBand(est.per.fluency_coherence)}</b></span>
            <span>Vocabulary <b className="tabular">{fmtBand(est.per.lexical_resource)}</b></span>
            <span>Grammar <b className="tabular">{fmtBand(est.per.grammar)}</b></span>
          </div>
          <Badge tone="amber">Experimental</Badge>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Stat label="Average speed" value={`${time ? Math.round((words / time) * 60) : 0} wpm`} />
        <Stat label="Words spoken" value={words} hint={`${Math.round(time)} s of answers`} />
        <Stat label="Fillers" value={fillers} hint={`${words ? ((100 * fillers) / words).toFixed(1) : 0} per 100 words`} />
        <Stat label="Mid-sentence pauses" value={midP} />
        <Stat label="Pauses over 1 s" value={longP} />
      </div>
    </Card>
  )
}

function AnswerView({ detail, index }: { detail: TestDetail; index: number }) {
  const item = detail.test.items[index]
  const status = detail.answers[index]?.status ?? 'missing'
  const testId = detail.test.id
  const { data, refresh } = usePolling<AnswerResponse>(
    `answer:${testId}:${index}:${status}`,
    () => api.answer(testId, index),
    (d) => busy(d.state.status),
    1500,
  )
  const r = data?.result
  const g = data?.grading

  return (
    <Card className="p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Part {item.part} · {item.topic}
          </p>
          {item.kind === 'cue_card' && item.cue_card ? null : (
            <h2 className="mt-1 text-lg font-semibold text-slate-900">{item.text}</h2>
          )}
        </div>
        <StatusPill status={data?.state.status ?? status} />
      </div>
      {item.kind === 'cue_card' && item.cue_card && (
        <div className="mt-3">
          <CueCard card={item.cue_card} />
        </div>
      )}

      <div className="mt-4">
        <AnswerPlayer testId={testId} index={index} />
      </div>

      {data?.state.status === 'error' && (
        <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">
          <span>Analysis failed: {data.state.error}</span>
          <Button size="sm" variant="secondary" onClick={() => api.reanalyze(testId, index).then(refresh)}>
            <RotateCcw className="size-4" /> Retry
          </Button>
        </div>
      )}

      {!r && data?.state.status !== 'error' && (
        <div className="mt-6 flex items-center gap-2 text-sm text-slate-500">
          <Spinner /> Transcribing and measuring your answer…
        </div>
      )}

      {r && (
        <div className="mt-6 space-y-6">
          <section>
            <h3 className="mb-2 text-sm font-semibold text-slate-500">What you said</h3>
            <Transcript words={r.words} pauses={r.fluency.pauses} />
          </section>

          {r.intended && r.intended.text !== r.verbatim.text && (
            <section className="rounded-xl bg-slate-50 p-4">
              <h3 className="mb-1 text-sm font-semibold text-slate-500">Without the hesitations</h3>
              <p className="text-slate-700">{r.intended.text}</p>
            </section>
          )}

          <section>
            <h3 className="mb-3 text-sm font-semibold text-slate-500">Band estimate &amp; feedback</h3>
            {g ? (
              <GradingView
                grading={g}
                learnerText={r.intended?.text ?? r.verbatim.text}
                onRegrade={() => api.regrade(testId, index).then(refresh)}
                loadBangla={() => api.bangla(testId, index).then((r) => r.bangla_summary)}
              />
            ) : (
              <GradingPending />
            )}
          </section>

          <section>
            <h3 className="mb-2 text-sm font-semibold text-slate-500">Fluency measurements</h3>
            <FluencyStats f={r.fluency} />
          </section>

          <p className="text-xs text-slate-400">
            {r.verbatim.model} · analysed in {Object.values(r.timings).reduce((a, b) => a + b, 0).toFixed(1)} s
          </p>
        </div>
      )}
    </Card>
  )
}
