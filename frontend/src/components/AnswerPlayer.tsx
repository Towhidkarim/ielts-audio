import { useEffect, useState } from 'react'
import { answerPath, audioUrl } from '../lib/audio'

/** Plays the candidate's own recording (fetched as bytes -> blob URL, see lib/audio.ts). */
export function AnswerPlayer({ testId, index }: { testId: string; index: number }) {
  const [src, setSrc] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    audioUrl(answerPath(testId, index))
      .then((u) => alive && setSrc(u))
      .catch(() => alive && setSrc(null))
    return () => {
      alive = false
    }
  }, [testId, index])
  if (!src) return null
  return <audio controls src={src} className="h-10 w-full" />
}
