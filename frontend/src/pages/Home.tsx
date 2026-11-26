import { useEffect, useState } from 'react'
import { ArrowRight, Clock, Mic, Shuffle, Timer } from 'lucide-react'
import { api } from '../api/client'
import type { BankQuestion, TestSummary } from '../api/types'
import { Badge, Button, Card, Spinner, cx } from '../components/ui'
import { fmtDate } from '../lib/format'
import { navigate } from '../lib/router'

export function Home() {
  const [questions, setQuestions] = useState<BankQuestion[]>([])
  const [recent, setRecent] = useState<TestSummary[]>([])
  const [part, setPart] = useState<1 | 2 | 3>(1)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.questions().then(setQuestions).catch((e) => setError(String(e)))
    api.tests().then(setRecent).catch(() => undefined)
  }, [])

  async function start(kind: 'full' | string) {
    setBusy(kind)
    setError(null)
    try {
      const d = kind === 'full' ? await api.createFull() : await api.createSingle(kind)
      navigate({ name: 'test', id: d.test.id })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setBusy(null)
    }
  }

  const list = questions.filter((q) => q.part === part)
  const byTopic = Object.entries(
    list.reduce<Record<string, BankQuestion[]>>((acc, q) => ((acc[q.topic] ??= []).push(q), acc), {}),
  )

  return (
    <div className="space-y-8">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">IELTS Speaking practice</h1>
        <p className="mt-1 text-slate-500">
          Answer out loud, then see exactly what you said, where you paused and how fluent you sounded.
        </p>
      </section>

      {error && <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <Card className="overflow-hidden">
        <div className="grid gap-6 p-6 sm:grid-cols-[1fr_auto] sm:items-center sm:p-8">
          <div>
            <Badge tone="brand">Full test</Badge>
            <h2 className="mt-3 text-xl font-semibold text-slate-900">Mock speaking test</h2>
            <p className="mt-1 max-w-xl text-slate-500">
              The three parts in order: questions about yourself, a cue card with one minute to prepare, then a
              discussion. Your answers are analysed while you continue.
            </p>
            <div className="mt-4 flex flex-wrap gap-4 text-sm text-slate-500">
              <span className="inline-flex items-center gap-1.5"><Clock className="size-4" /> about 12 minutes</span>
              <span className="inline-flex items-center gap-1.5"><Mic className="size-4" /> 16 questions</span>
              <span className="inline-flex items-center gap-1.5"><Timer className="size-4" /> timed like the real test</span>
            </div>
          </div>
          <Button size="lg" onClick={() => start('full')} disabled={busy !== null}>
            {busy === 'full' ? <Spinner /> : null} Start mock test <ArrowRight className="size-4" />
          </Button>
        </div>
      </Card>

      <Card className="p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Practise one question</h2>
            <p className="text-sm text-slate-500">Pick any question and get feedback on a single answer.</p>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex rounded-xl bg-slate-100 p-1">
              {([1, 2, 3] as const).map((p) => (
                <button
                  key={p}
                  onClick={() => setPart(p)}
                  className={cx(
                    'rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                    part === p ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700',
                  )}
                >
                  Part {p}
                </button>
              ))}
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={!list.length || busy !== null}
              onClick={() => start(list[Math.floor(Math.random() * list.length)].id)}
            >
              <Shuffle className="size-4" /> Random
            </Button>
          </div>
        </div>

        <div className="mt-6 grid gap-6 sm:grid-cols-2">
          {byTopic.map(([topic, qs]) => (
            <div key={topic}>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">{topic}</h3>
              <ul className="space-y-1">
                {qs.map((q) => (
                  <li key={q.id}>
                    <button
                      onClick={() => start(q.id)}
                      disabled={busy !== null}
                      className="group flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50"
                    >
                      <span>{q.text}</span>
                      {busy === q.id ? (
                        <Spinner />
                      ) : (
                        <ArrowRight className="size-4 shrink-0 text-slate-300 group-hover:text-brand-600" />
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Card>

      {recent.length > 0 && (
        <section>
          <h2 className="mb-3 text-sm font-semibold text-slate-500">Recent sessions</h2>
          <Card className="divide-y divide-slate-100">
            {recent.slice(0, 8).map((t) => (
              <button
                key={t.id}
                onClick={() =>
                  navigate(t.n_done < t.n_items && t.mode === 'full' ? { name: 'test', id: t.id } : { name: 'results', id: t.id })
                }
                className="flex w-full items-center justify-between gap-4 px-5 py-3 text-left hover:bg-slate-50"
              >
                <div>
                  <div className="text-sm font-medium text-slate-800">{t.title}</div>
                  <div className="text-xs text-slate-500">{fmtDate(t.created)}</div>
                </div>
                <div className="flex items-center gap-3 text-sm text-slate-500">
                  <span className="tabular">
                    {t.n_done}/{t.n_items} analysed
                  </span>
                  <ArrowRight className="size-4 text-slate-300" />
                </div>
              </button>
            ))}
          </Card>
        </section>
      )}
    </div>
  )
}
