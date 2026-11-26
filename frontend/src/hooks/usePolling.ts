import { useEffect, useLayoutEffect, useRef, useState } from 'react'

/**
 * Fetch `load` now and every `intervalMs` while `shouldContinue(data)` is true.
 * Re-runs when `key` changes.
 */
export function usePolling<T>(
  key: string,
  load: () => Promise<T>,
  shouldContinue: (data: T) => boolean,
  intervalMs = 1500,
) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const loadRef = useRef(load)
  const contRef = useRef(shouldContinue)
  useLayoutEffect(() => {
    loadRef.current = load
    contRef.current = shouldContinue
  })
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    let alive = true
    let timer: number | undefined
    const run = async () => {
      try {
        const d = await loadRef.current()
        if (!alive) return
        setData(d)
        setError(null)
        if (contRef.current(d)) timer = window.setTimeout(run, intervalMs)
      } catch (e) {
        if (!alive) return
        setError(e instanceof Error ? e.message : String(e))
        timer = window.setTimeout(run, intervalMs * 2)
      }
    }
    void run()
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [key, intervalMs, nonce])

  return { data, error, refresh: () => setNonce((n) => n + 1) }
}
