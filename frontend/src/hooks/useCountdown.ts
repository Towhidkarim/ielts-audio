import { useEffect, useLayoutEffect, useRef, useState } from 'react'

/** Countdown that calls onDone once when it reaches zero. start(seconds) (re)starts it, cancel() stops it. */
export function useCountdown(onDone: () => void) {
  const [remaining, setRemaining] = useState(0)
  const [running, setRunning] = useState(false)
  const endAt = useRef(0)
  const timer = useRef<number | null>(null)
  const doneRef = useRef(onDone)
  useLayoutEffect(() => {
    doneRef.current = onDone
  })

  function clear() {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = null
  }

  function start(seconds: number) {
    clear()
    endAt.current = performance.now() + seconds * 1000
    setRemaining(seconds)
    setRunning(true)
    timer.current = window.setInterval(() => {
      const left = Math.max(0, (endAt.current - performance.now()) / 1000)
      setRemaining(left)
      if (left <= 0) {
        clear()
        setRunning(false)
        doneRef.current()
      }
    }, 200)
  }

  function cancel() {
    clear()
    setRunning(false)
  }

  useEffect(() => clear, [])

  return { remaining, running, start, cancel }
}
