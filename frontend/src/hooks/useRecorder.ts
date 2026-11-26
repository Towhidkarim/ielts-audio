import { useEffect, useRef, useState } from 'react'

const MIME_CANDIDATES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/webm', 'audio/mp4']

export type MicState = 'idle' | 'requesting' | 'ready' | 'denied' | 'error'

/**
 * Microphone recorder (MediaRecorder) with a live input level for a meter.
 * The mic stream is opened once and reused across questions.
 */
export function useRecorder() {
  const [mic, setMic] = useState<MicState>('idle')
  const [recording, setRecording] = useState(false)
  const [level, setLevel] = useState(0)
  const [elapsed, setElapsed] = useState(0)

  const stream = useRef<MediaStream | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const raf = useRef<number | null>(null)
  const analyser = useRef<AnalyserNode | null>(null)
  const audioCtx = useRef<AudioContext | null>(null)
  const startedAt = useRef(0)
  const resolveStop = useRef<((b: Blob | null) => void) | null>(null)

  async function ensureMic(): Promise<boolean> {
    if (stream.current) return true
    setMic('requesting')
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      })
      stream.current = s
      const ctx = new AudioContext()
      audioCtx.current = ctx
      // created after an await, so it may start suspended (no user activation) and read silence
      void ctx.resume()
      const node = ctx.createAnalyser()
      node.fftSize = 1024
      ctx.createMediaStreamSource(s).connect(node)
      analyser.current = node
      setMic('ready')
      tick()
      return true
    } catch (e) {
      setMic(e instanceof DOMException && e.name === 'NotAllowedError' ? 'denied' : 'error')
      return false
    }
  }

  function tick() {
    const node = analyser.current
    if (node) {
      const buf = new Float32Array(node.fftSize)
      node.getFloatTimeDomainData(buf)
      let sum = 0
      for (const v of buf) sum += v * v
      const rms = Math.sqrt(sum / buf.length)
      setLevel(Math.min(1, rms * 6))
      if (recorder.current?.state === 'recording') setElapsed((performance.now() - startedAt.current) / 1000)
    }
    raf.current = requestAnimationFrame(tick)
  }

  async function start(): Promise<boolean> {
    if (!(await ensureMic()) || !stream.current) return false
    if (audioCtx.current?.state === 'suspended') void audioCtx.current.resume()
    const mimeType = MIME_CANDIDATES.find((m) => MediaRecorder.isTypeSupported(m))
    const rec = new MediaRecorder(stream.current, mimeType ? { mimeType } : undefined)
    chunks.current = []
    rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data)
    rec.onstop = () => {
      const blob = chunks.current.length ? new Blob(chunks.current, { type: rec.mimeType }) : null
      resolveStop.current?.(blob)
      resolveStop.current = null
    }
    recorder.current = rec
    startedAt.current = performance.now()
    setElapsed(0)
    rec.start(250)
    setRecording(true)
    return true
  }

  /** Stop and return the recording (null if nothing was recorded). */
  function stop(): Promise<Blob | null> {
    const rec = recorder.current
    if (!rec || rec.state === 'inactive') return Promise.resolve(null)
    return new Promise((resolve) => {
      resolveStop.current = (b) => {
        setRecording(false)
        resolve(b)
      }
      rec.stop()
    })
  }

  /** Stop and throw the recording away (e.g. "repeat the question"). */
  async function discard() {
    await stop()
    chunks.current = []
  }

  useEffect(
    () => () => {
      if (raf.current) cancelAnimationFrame(raf.current)
      recorder.current?.state === 'recording' && recorder.current.stop()
      stream.current?.getTracks().forEach((t) => t.stop())
      void audioCtx.current?.close()
    },
    [],
  )

  return { mic, recording, level, elapsed, ensureMic, start, stop, discard }
}
