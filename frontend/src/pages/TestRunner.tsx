import { useEffect, useRef, useState } from 'react'
import { Captions, CaptionsOff, Check, CircleStop, Mic, MicOff, Repeat2, SkipForward, Volume2 } from 'lucide-react'
import { api } from '../api/client'
import type { TestDetail, TestItem } from '../api/types'
import { CueCard } from '../components/CueCard'
import { Layout } from '../components/Layout'
import { LevelMeter } from '../components/LevelMeter'
import { Button, Card, Spinner, cx } from '../components/ui'
import { useCountdown } from '../hooks/useCountdown'
import { useRecorder } from '../hooks/useRecorder'
import { playClips, preloadClips, stopExaminer } from '../lib/audio'
import { fmtSeconds } from '../lib/format'
import { navigate } from '../lib/router'

type Phase = 'loading' | 'ready' | 'examiner' | 'prep' | 'answering' | 'finishing' | 'error'
type Upload = 'uploading' | 'sent' | 'failed'

export function TestRunner({ testId }: { testId: string }) {
  const [detail, setDetail] = useState<TestDetail | null>(null)
  const [phase, setPhase] = useState<Phase>('loading')
  const [idx, setIdx] = useState(0)
  const [subtitles, setSubtitles] = useState(true)
  const [uploads, setUploads] = useState<Record<number, Upload>>({})
  const [error, setError] = useState<string | null>(null)

  const rec = useRecorder()
  const runId = useRef(0)                     // bumps on every new flow; stale async steps check it and stop
  const idxRef = useRef(0)
  const prepped = useRef(new Set<number>())   // cue cards whose prep time is over
  const blobs = useRef(new Map<number, Blob>()) // kept for retrying failed uploads

  const items = detail?.test.items ?? []
  const item: TestItem | undefined = items[idx]

  const prep = useCountdown(() => void afterPrep())
  const cap = useCountdown(() => void finishAnswer())

  useEffect(() => {
    api
      .test(testId)
      .then((d) => {
        setDetail(d)
        const first = d.answers.findIndex((a) => a.status === 'missing')
        if (first === -1) return navigate({ name: 'results', id: testId })
        idxRef.current = first
        setIdx(first)
        setPhase('ready')
        preloadClips([...d.test.items[first].pre, d.test.items[first].question_id])
      })
      .catch((e) => {
        setError(String(e))
        setPhase('error')
      })
    return () => {
      runId.current++
      stopExaminer()
    }
  }, [testId])

  // ---------------------------------------------------------------- flow

  async function runItem(i: number, opts: { skipPre?: boolean } = {}) {
    const token = ++runId.current
    const it = items[i]
    idxRef.current = i
    setIdx(i)
    setPhase('examiner')
    const nxt = items[i + 1]
    if (nxt) preloadClips([...nxt.pre, nxt.question_id])
    try {
      await playClips([...(opts.skipPre ? [] : it.pre), it.question_id])
    } catch {
      return // cancelled
    }
    if (token !== runId.current) return
    if (it.kind === 'cue_card' && it.prep_s > 0 && !prepped.current.has(i)) {
      setPhase('prep')
      prep.start(it.prep_s)
      return
    }
    await beginAnswer(token)
  }

  async function afterPrep() {
    prep.cancel()
    const token = ++runId.current
    prepped.current.add(idxRef.current)
    setPhase('examiner')
    try {
      await playClips(['ex_part2_start'])
    } catch {
      return
    }
    if (token === runId.current) await beginAnswer(token)
  }

  async function beginAnswer(token: number) {
    const ok = await rec.start()
    if (token !== runId.current) {
      await rec.discard()
      return
    }
    if (!ok) {
      setPhase('ready')
      return
    }
    setPhase('answering')
    cap.start(items[idxRef.current].max_s)
  }

  async function finishAnswer() {
    cap.cancel()
    runId.current++
    const i = idxRef.current
    const blob = await rec.stop()
    if (blob) void upload(i, blob)
    const next = i + 1
    if (next < items.length) void runItem(next)
    else void finish()
  }

  async function upload(i: number, blob: Blob) {
    blobs.current.set(i, blob)
    setUploads((u) => ({ ...u, [i]: 'uploading' }))
    try {
      await api.uploadAnswer(testId, i, blob)
      blobs.current.delete(i)
      setUploads((u) => ({ ...u, [i]: 'sent' }))
    } catch {
      setUploads((u) => ({ ...u, [i]: 'failed' }))
    }
  }

  async function finish() {
    const token = ++runId.current
    setPhase('finishing')
    try {
      await playClips(detail?.test.outro ?? [])
    } catch {
      /* skipped */
    }
    if (token === runId.current) navigate({ name: 'results', id: testId })
  }

  // ---------------------------------------------------------------- controls

  function skipExaminer() {
    runId.current++
    stopExaminer()
    const it = items[idxRef.current]
    if (it.kind === 'cue_card' && it.prep_s > 0 && !prepped.current.has(idxRef.current)) {
      setPhase('prep')
      prep.start(it.prep_s)
    } else {
      void beginAnswer(runId.current)
    }
  }

  async function repeatQuestion() {
    cap.cancel()
    runId.current++
    await rec.discard()
    void runItem(idxRef.current, { skipPre: true })
  }

  async function endEarly() {
    runId.current++
    stopExaminer()
    prep.cancel()
    cap.cancel()
    const blob = await rec.stop()
    if (blob && phase === 'answering') await upload(idxRef.current, blob)
    navigate({ name: 'results', id: testId })
  }

  async function begin() {
    if (!(await rec.ensureMic())) return
    void runItem(idxRef.current)
  }

  // ---------------------------------------------------------------- render

  const analysing = Object.values(uploads).filter((u) => u !== 'failed').length
  const failed = Object.entries(uploads).filter(([, u]) => u === 'failed').map(([i]) => Number(i))

  return (
    <Layout
      right={
        <div className="flex items-center gap-2">
          <button
            onClick={() => setSubtitles((s) => !s)}
            className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-slate-500 hover:bg-slate-100"
            title="Show the question text"
          >
            {subtitles ? <Captions className="size-4" /> : <CaptionsOff className="size-4" />}
            <span className="hidden sm:inline">Subtitles</span>
          </button>
          {phase !== 'loading' && phase !== 'error' && (
            <Button variant="ghost" size="sm" onClick={endEarly}>
              End test
            </Button>
          )}
        </div>
      }
    >
      {phase === 'loading' && (
        <div className="grid place-items-center py-24 text-slate-500">
          <Spinner className="size-6" />
        </div>
      )}
      {phase === 'error' && <div className="rounded-xl bg-rose-50 px-4 py-3 text-rose-700">{error}</div>}

      {detail && item && phase !== 'loading' && phase !== 'error' && (
        <div className="mx-auto max-w-3xl space-y-6">
          <Progress items={items} idx={idx} />

          <Card className="p-6 sm:p-10">
            {phase === 'ready' && (
              <ReadyPanel
                mic={rec.mic}
                level={rec.level}
                resumed={idx > 0}
                single={detail.test.mode === 'single'}
                onStart={begin}
              />
            )}

            {phase === 'examiner' && (
              <div className="text-center">
                <Speaking />
                <p className="mt-4 text-sm font-medium text-slate-500">The examiner is speaking…</p>
                {item.kind === 'cue_card' && item.cue_card ? (
                  <div className="mt-6">
                    <CueCard card={item.cue_card} />
                  </div>
                ) : (
                  subtitles && <p className="mt-6 text-2xl font-semibold leading-snug text-slate-900">{item.text}</p>
                )}
                <Button variant="ghost" size="sm" className="mt-8" onClick={skipExaminer}>
                  <SkipForward className="size-4" /> Skip
                </Button>
              </div>
            )}

            {phase === 'prep' && item.cue_card && (
              <div className="space-y-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-slate-500">Preparation time</p>
                    <p className="text-sm text-slate-400">Make notes if you like. You'll speak for up to 2 minutes.</p>
                  </div>
                  <div className="text-4xl font-semibold text-slate-900 tabular">{fmtSeconds(Math.ceil(prep.remaining))}</div>
                </div>
                <TimeBar fraction={1 - prep.remaining / item.prep_s} tone="amber" />
                <CueCard card={item.cue_card} />
                <div className="flex justify-end">
                  <Button onClick={() => void afterPrep()}>
                    <Mic className="size-4" /> I'm ready to speak
                  </Button>
                </div>
              </div>
            )}

            {phase === 'answering' && (
              <div className="text-center">
                {item.kind === 'cue_card' && item.cue_card ? (
                  <div className="mb-8">
                    <CueCard card={item.cue_card} />
                  </div>
                ) : (
                  subtitles && <p className="mb-8 text-xl font-semibold leading-snug text-slate-900">{item.text}</p>
                )}
                <div className="relative mx-auto grid size-20 place-items-center">
                  <span className="absolute inset-0 rounded-full bg-rose-500/30 pulse-ring" />
                  <span className="relative grid size-16 place-items-center rounded-full bg-rose-500 text-white shadow-lg shadow-rose-500/30">
                    <Mic className="size-7" />
                  </span>
                </div>
                <p className="mt-4 text-sm font-medium text-rose-600">Recording</p>
                <p className="mt-1 text-3xl font-semibold text-slate-900 tabular">
                  {fmtSeconds(rec.elapsed)} <span className="text-lg font-normal text-slate-400">/ {fmtSeconds(item.max_s)}</span>
                </p>
                <div className="mx-auto mt-4 max-w-sm">
                  <LevelMeter level={rec.level} active />
                  <TimeBar fraction={rec.elapsed / item.max_s} tone="rose" />
                </div>
                <div className="mt-8 flex justify-center gap-3">
                  {item.kind !== 'cue_card' && (
                    <Button variant="secondary" onClick={() => void repeatQuestion()}>
                      <Repeat2 className="size-4" /> Repeat question
                    </Button>
                  )}
                  <Button onClick={() => void finishAnswer()}>
                    <CircleStop className="size-4" /> I'm done
                  </Button>
                </div>
              </div>
            )}

            {phase === 'finishing' && (
              <div className="py-6 text-center">
                <Speaking />
                <p className="mt-4 text-lg font-semibold text-slate-900">That's the end of the test.</p>
                <p className="mt-1 text-slate-500">Taking you to your results…</p>
              </div>
            )}
          </Card>

          <div className="flex min-h-6 flex-wrap items-center justify-between gap-2 text-sm text-slate-500">
            <span>
              {analysing > 0 && (
                <span className="inline-flex items-center gap-1.5">
                  <Check className="size-4 text-emerald-500" /> {analysing} answer{analysing > 1 ? 's' : ''} sent for analysis
                </span>
              )}
            </span>
            {failed.length > 0 && (
              <span className="inline-flex items-center gap-2 text-rose-600">
                Upload failed for {failed.length} answer{failed.length > 1 ? 's' : ''}
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => failed.forEach((i) => blobs.current.has(i) && void upload(i, blobs.current.get(i)!))}
                >
                  Retry
                </Button>
              </span>
            )}
          </div>
        </div>
      )}
    </Layout>
  )
}

// ------------------------------------------------------------------ pieces

function Progress({ items, idx }: { items: TestItem[]; idx: number }) {
  const item = items[idx]
  const parts = [1, 2, 3].filter((p) => items.some((i) => i.part === p))
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <p className="text-sm font-semibold text-slate-800">
          Part {item.part}
          <span className="font-normal text-slate-400"> · {item.topic}</span>
        </p>
        <p className="text-sm text-slate-500 tabular">
          {idx + 1} / {items.length}
        </p>
      </div>
      <div className="flex gap-1.5">
        {parts.map((p) => {
          const its = items.filter((i) => i.part === p)
          return (
            <div key={p} className="flex flex-1 gap-0.5" style={{ flexGrow: its.length }}>
              {its.map((i) => (
                <span
                  key={i.index}
                  className={cx(
                    'h-1.5 flex-1 rounded-full',
                    i.index < idx ? 'bg-brand-500' : i.index === idx ? 'bg-brand-300' : 'bg-slate-200',
                  )}
                />
              ))}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function TimeBar({ fraction, tone }: { fraction: number; tone: 'rose' | 'amber' }) {
  const f = Math.max(0, Math.min(1, fraction))
  return (
    <div className="mt-2 h-1 overflow-hidden rounded-full bg-slate-100">
      <div
        className={cx('h-full rounded-full transition-[width] duration-200', tone === 'rose' ? 'bg-rose-400' : 'bg-amber-400')}
        style={{ width: `${f * 100}%` }}
      />
    </div>
  )
}

function Speaking() {
  return (
    <div className="relative mx-auto grid size-20 place-items-center">
      <span className="absolute inset-0 rounded-full bg-brand-500/20 pulse-ring" />
      <span className="relative grid size-16 place-items-center rounded-full bg-brand-600 text-white shadow-lg shadow-brand-600/30">
        <Volume2 className="size-7" />
      </span>
    </div>
  )
}

function ReadyPanel({
  mic,
  level,
  resumed,
  single,
  onStart,
}: {
  mic: ReturnType<typeof useRecorder>['mic']
  level: number
  resumed: boolean
  single: boolean
  onStart: () => void
}) {
  return (
    <div className="text-center">
      <div className="mx-auto grid size-16 place-items-center rounded-full bg-slate-100 text-slate-500">
        {mic === 'denied' || mic === 'error' ? <MicOff className="size-7" /> : <Mic className="size-7" />}
      </div>
      <h2 className="mt-4 text-xl font-semibold text-slate-900">
        {resumed ? 'Continue your test' : single ? 'Ready when you are' : 'Before you start'}
      </h2>
      <p className="mx-auto mt-2 max-w-md text-slate-500">
        Use headphones if you can, and find a quiet place. The examiner will ask each question out loud; recording
        starts automatically when the question ends.
      </p>
      {mic === 'ready' && (
        <div className="mx-auto mt-6 max-w-xs">
          <LevelMeter level={level} active />
          <p className="mt-1 text-xs text-slate-400">Say something to check your microphone</p>
        </div>
      )}
      {mic === 'denied' && (
        <p className="mt-4 text-sm text-rose-600">Microphone access was blocked. Allow it in the browser's address bar, then try again.</p>
      )}
      {mic === 'error' && <p className="mt-4 text-sm text-rose-600">No microphone found.</p>}
      <Button size="lg" className="mt-8" onClick={onStart} disabled={mic === 'requesting'}>
        {mic === 'requesting' ? <Spinner /> : <Mic className="size-4" />}
        {resumed ? 'Continue' : 'Start'}
      </Button>
    </div>
  )
}
