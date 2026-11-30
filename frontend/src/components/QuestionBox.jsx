import { useState } from 'react'
import { askQuestion } from '../api'
import { DEMO_QUESTIONS, NOT_FOUND } from '../config'
import AnswerCard from './AnswerCard'
import EvidenceModal from './EvidenceModal'

export default function QuestionBox() {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)
  const [checks, setChecks] = useState({})

  async function run(q) {
    const text = q.trim()
    if (!text || loading) return
    setQuestion(text)
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const r = await askQuestion(text)
      setResult(r)
      const demo = DEMO_QUESTIONS.find(d => d.text === text)
      if (demo) {
        const isFound = r.status ? r.status !== 'not_found' : r.found === true
        const pass = demo.expect === 'answer'
          ? isFound && r.citations?.length > 0
          : !isFound && r.answer === NOT_FOUND
        setChecks(c => ({ ...c, [text]: pass }))
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="space-y-5">
      <form onSubmit={e => { e.preventDefault(); run(question) }} className="flex gap-2">
        <input
          value={question}
          onChange={e => setQuestion(e.target.value)}
          placeholder="Ask anything about the three annual reports…"
          className="flex-1 rounded-xl border border-slate-300 px-4 py-3 shadow-sm focus:outline-blue-500"
        />
        <button
          disabled={loading}
          className="rounded-xl bg-blue-600 px-6 py-3 font-medium text-white shadow-sm hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? 'Searching…' : 'Ask'}
        </button>
      </form>

      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Demo questions (3 answerable, 2 unanswerable)
        </h3>
        <div className="flex flex-wrap gap-2">
          {DEMO_QUESTIONS.map(d => {
            const status = checks[d.text]
            return (
              <button
                key={d.text}
                onClick={() => run(d.text)}
                disabled={loading}
                className="flex items-center gap-2 rounded-full border bg-white px-3 py-1.5 text-sm hover:border-blue-400 hover:bg-blue-50 disabled:opacity-50"
              >
                <span className={d.expect === 'answer' ? 'text-emerald-600' : 'text-slate-500'}>
                  {d.expect === 'answer' ? '●' : '○'}
                </span>
                {d.text}
                {status === true && <span className="text-emerald-600">✓ pass</span>}
                {status === false && <span className="text-red-600">✗ fail</span>}
              </button>
            )
          })}
        </div>
        <p className="mt-2 text-xs text-slate-400">
          ● expected to be answered with citations · ○ expected to return exactly "{NOT_FOUND}"
        </p>
      </div>

      {error && (
        <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          Could not reach the server: {error}
        </p>
      )}

      {loading && <div className="h-24 animate-pulse rounded-xl bg-slate-200" />}
      {result && <AnswerCard result={result} onCitationClick={setSelected} />}
      <EvidenceModal citation={selected} onClose={() => setSelected(null)} />
    </section>
  )
}