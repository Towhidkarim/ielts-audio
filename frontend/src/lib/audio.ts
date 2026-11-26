import { api } from '../api/client'

/**
 * Examiner and answer audio is fetched as bytes and played from blob: URLs.
 * Download managers (IDM) intercept audio URLs and audio/* responses, but not blobs.
 */
const urlCache = new Map<string, Promise<string>>()

export function audioUrl(path: string): Promise<string> {
  let p = urlCache.get(path)
  if (!p) {
    p = api.audioBytes(path).then((buf) => URL.createObjectURL(new Blob([buf], { type: 'audio/wav' })))
    p.catch(() => urlCache.delete(path))
    urlCache.set(path, p)
  }
  return p
}

export const clipPath = (clipId: string) => `/audio/${clipId}`
export const answerPath = (testId: string, index: number) => `/tests/${testId}/answers/${index}/audio`

/** Warm the cache so the next question starts without a network gap. */
export function preloadClips(ids: string[]) {
  for (const id of ids) void audioUrl(clipPath(id)).catch(() => undefined)
}

/** One shared <audio> element for examiner speech. */
let player: HTMLAudioElement | null = null
let cancelCurrent: (() => void) | null = null

export function stopExaminer() {
  cancelCurrent?.()
  cancelCurrent = null
  if (player) {
    player.pause()
    player.removeAttribute('src')
  }
}

/** Play clips in order. Resolves when finished; rejects with 'cancelled' if stopExaminer() is called. */
export async function playClips(ids: string[], onClip?: (id: string) => void): Promise<void> {
  stopExaminer()
  player ??= new Audio()
  const el = player
  let cancelled = false
  cancelCurrent = () => {
    cancelled = true
  }
  for (const id of ids) {
    if (cancelled) throw new Error('cancelled')
    let url: string
    try {
      url = await audioUrl(clipPath(id))
    } catch {
      continue // missing clip: skip rather than block the test
    }
    if (cancelled) throw new Error('cancelled')
    onClip?.(id)
    await new Promise<void>((resolve, reject) => {
      const done = () => {
        cleanup()
        resolve()
      }
      const fail = () => {
        cleanup()
        resolve() // a failed clip should not stall the exam
      }
      const poll = window.setInterval(() => {
        if (cancelled) {
          cleanup()
          reject(new Error('cancelled'))
        }
      }, 100)
      const cleanup = () => {
        window.clearInterval(poll)
        el.removeEventListener('ended', done)
        el.removeEventListener('error', fail)
      }
      el.addEventListener('ended', done)
      el.addEventListener('error', fail)
      el.src = url
      el.play().catch(fail)
    })
  }
  cancelCurrent = null
}
