import { useEffect, useMemo, useState } from 'react'
import { getComparison, getMetrics } from './api'
import { METRIC_LABELS } from './config'
import Header from './components/Header'
import MockBanner from './components/MockBanner'
import MetricChart from './components/MetricChart'
import MetricTable from './components/MetricTable'
import QuestionBox from './components/QuestionBox'

export default function App() {
  const [metrics, setMetrics] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [metric, setMetric] = useState('')
  const [year, setYear] = useState('')
  const [comparison, setComparison] = useState(null)

  useEffect(() => {
    getMetrics()
      .then(d => setMetrics(d.metrics))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const metricNames = useMemo(() => [...new Set(metrics.map(m => m.metric))], [metrics])
  const activeMetric = metric || metricNames[0]
  const years = useMemo(
    () => [...new Set(metrics.filter(m => m.metric === activeMetric).map(m => m.fiscal_year))],
    [metrics, activeMetric],
  )
  const activeYear = year || years[0]
  const rows = metrics.filter(m => m.metric === activeMetric && m.fiscal_year === activeYear)

  useEffect(() => {
    if (!activeMetric) return
    let cancelled = false
    getComparison(activeMetric)
      .then(c => { if (!cancelled) setComparison(c) })
      .catch(() => { if (!cancelled) setComparison(null) })
    return () => { cancelled = true }
  }, [activeMetric])

  return (
    <div className="min-h-screen bg-slate-100">
      <MockBanner />
      <Header />

      <main className="mx-auto max-w-6xl space-y-8 p-6">
        <section className="space-y-5 rounded-2xl bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">Company comparison</h2>
            {years.length > 0 && (
              <label className="flex items-center gap-2 text-sm text-slate-600">
                Fiscal year
                <select
                  value={activeYear}
                  onChange={e => setYear(e.target.value)}
                  className="rounded-lg border px-3 py-1.5"
                >
                  {years.map(y => <option key={y}>{y}</option>)}
                </select>
              </label>
            )}
          </div>

          {loading && <div className="h-64 animate-pulse rounded-xl bg-slate-200" />}
          {error && (
            <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
              Failed to load metrics: {error}
            </p>
          )}

          {!loading && !error && metrics.length === 0 && (
            <p className="text-slate-500">No metrics available yet.</p>
          )}

          {!loading && !error && metrics.length > 0 && (
            <>
              <div className="flex flex-wrap gap-2">
                {metricNames.map(m => (
                  <button
                    key={m}
                    onClick={() => { setMetric(m); setYear('') }}
                    className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
                      m === activeMetric
                        ? 'bg-blue-600 text-white shadow'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {METRIC_LABELS[m] ?? m}
                  </button>
                ))}
              </div>
              <MetricChart rows={rows} comparison={comparison} />
              <MetricTable rows={rows} />
            </>
          )}
        </section>

        <section className="space-y-4 rounded-2xl bg-white p-6 shadow-sm">
          <div>
            <h2 className="text-xl font-semibold">Ask the reports</h2>
            <p className="text-sm text-slate-500">
              Answers come only from the three annual reports and always cite company, report, and page.
            </p>
          </div>
          <QuestionBox />
        </section>

        <footer className="pb-6 text-center text-xs text-slate-400">
          Page numbers are one-based physical PDF pages. Printed page labels are shown separately where available.
        </footer>
      </main>
    </div>
  )
}