import { useSyncExternalStore } from 'react'

/** Minimal hash router: #/ , #/test/:id , #/results/:id */
export type Route =
  | { name: 'home' }
  | { name: 'test'; id: string }
  | { name: 'results'; id: string; index?: number }

function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, '').split('/').filter(Boolean)
  if (parts[0] === 'test' && parts[1]) return { name: 'test', id: parts[1] }
  if (parts[0] === 'results' && parts[1]) {
    const index = parts[2] !== undefined ? Number(parts[2]) : undefined
    return { name: 'results', id: parts[1], index: Number.isFinite(index) ? index : undefined }
  }
  return { name: 'home' }
}

const subscribe = (cb: () => void) => {
  window.addEventListener('hashchange', cb)
  return () => window.removeEventListener('hashchange', cb)
}

export function useRoute(): Route {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  return parse(hash)
}

export function navigate(route: Route) {
  const hash =
    route.name === 'home'
      ? '#/'
      : route.name === 'test'
        ? `#/test/${route.id}`
        : `#/results/${route.id}${route.index !== undefined ? `/${route.index}` : ''}`
  if (window.location.hash !== hash) window.location.hash = hash
}
