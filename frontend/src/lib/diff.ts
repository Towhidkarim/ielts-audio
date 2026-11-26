/** Word-level diff: marks words in `after` that are not part of the longest common subsequence with `before`. */
export interface DiffToken {
  text: string
  added: boolean
}

const norm = (w: string) => w.toLowerCase().replace(/[^\p{L}\p{N}']/gu, '')

export function diffWords(before: string, after: string): DiffToken[] {
  const a = before.split(/\s+/).filter(Boolean).map(norm)
  const bRaw = after.split(/\s+/).filter(Boolean)
  const b = bRaw.map(norm)
  const n = a.length
  const m = b.length
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0))
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      dp[i][j] = a[i] === b[j] && a[i] !== '' ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
  const kept = new Set<number>()
  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (a[i] === b[j] && a[i] !== '') {
      kept.add(j)
      i++
      j++
    } else if (dp[i + 1][j] >= dp[i][j + 1]) i++
    else j++
  }
  return bRaw.map((text, k) => ({ text, added: !kept.has(k) }))
}
