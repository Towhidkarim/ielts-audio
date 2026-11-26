import type { ReactNode } from 'react'
import { AudioLines } from 'lucide-react'
import { navigate } from '../lib/router'

export function Layout({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-slate-200/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between px-4 sm:px-6">
          <button onClick={() => navigate({ name: 'home' })} className="flex items-center gap-2 font-semibold text-slate-800">
            <span className="grid size-8 place-items-center rounded-lg bg-brand-600 text-white">
              <AudioLines className="size-4.5" />
            </span>
            Speaking Practice
            <span className="rounded-md bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-700">
              Experimental
            </span>
          </button>
          {right}
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6">{children}</main>
    </div>
  )
}
