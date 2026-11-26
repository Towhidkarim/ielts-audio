import type { AnswerResponse, AnswerState, BankQuestion, Health, TestDetail, TestSummary } from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init)
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = (await res.json()).detail ?? detail
    } catch {
      /* not JSON */
    }
    throw new Error(`${res.status}: ${detail}`)
  }
  return res.json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'content-type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  health: () => request<Health>('/health'),
  questions: () => request<BankQuestion[]>('/questions'),
  tests: () => request<TestSummary[]>('/tests'),
  test: (id: string) => request<TestDetail>(`/tests/${id}`),
  createFull: () => request<TestDetail>('/tests', json({ mode: 'full' })),
  createSingle: (questionId: string) => request<TestDetail>('/tests', json({ mode: 'single', question_id: questionId })),
  answer: (id: string, index: number) => request<AnswerResponse>(`/tests/${id}/answers/${index}`),
  regrade: (id: string, index: number) =>
    request<AnswerState>(`/tests/${id}/answers/${index}/regrade`, { method: 'POST' }),
  bangla: (id: string, index: number) =>
    request<{ bangla_summary: string }>(`/tests/${id}/answers/${index}/bangla`, { method: 'POST' }),
  reanalyze: (id: string, index: number) =>
    request<AnswerState>(`/tests/${id}/answers/${index}/reanalyze`, { method: 'POST' }),

  uploadAnswer: (id: string, index: number, blob: Blob) => {
    const ext = blob.type.includes('ogg') ? 'ogg' : blob.type.includes('mp4') ? 'm4a' : 'webm'
    const form = new FormData()
    form.append('audio', blob, `answer.${ext}`)
    return request<AnswerState>(`/tests/${id}/answers/${index}`, { method: 'POST', body: form })
  },

  /** Raw audio bytes (served as octet-stream so download managers don't intercept). */
  audioBytes: async (path: string): Promise<ArrayBuffer> => {
    const res = await fetch(`/api${path}`)
    if (!res.ok) throw new Error(`${res.status}: audio not found`)
    return res.arrayBuffer()
  },
}
