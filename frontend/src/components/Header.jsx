import { COMPANIES } from '../config'

export default function Header() {
  return (
    <header className="bg-gradient-to-r from-slate-900 via-slate-800 to-blue-900 text-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-6 py-8 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">
            FinLens <span className="text-blue-300">AI</span>
          </h1>
          <p className="mt-1 text-sm text-slate-300">
            Evidence-grounded insights from annual reports. Every number and answer cites its page.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {Object.values(COMPANIES).map(c => (
            <span
              key={c.name}
              className="flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-sm"
            >
              <span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color }} />
              {c.name}
            </span>
          ))}
        </div>
      </div>
    </header>
  )
}