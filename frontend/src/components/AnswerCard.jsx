export default function AnswerCard({ result, onCitationClick }) {
  const hasCitations = result.citations?.length > 0
  const isFound = result.status ? result.status !== 'not_found' : Boolean(result.found)
  const isPartial = result.status === 'partially_answered'

  return (
    <div className="rounded-xl border bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${
            isPartial
              ? 'bg-amber-100 text-amber-800'
              : isFound
                ? 'bg-emerald-100 text-emerald-800'
                : 'bg-slate-200 text-slate-700'
          }`}
        >
          {isPartial ? 'Partially answered' : isFound ? 'Grounded answer' : 'Not answerable from the reports'}
        </span>
        {isPartial && result.missing_companies?.length > 0 && (
          <span className="text-xs text-amber-800">
            Missing evidence for: {result.missing_companies.join(', ')}
          </span>
        )}
      </div>

      <p className={`mt-3 leading-relaxed ${isFound ? 'text-slate-900' : 'font-semibold text-slate-700'}`}>
        {result.answer}
      </p>

      {isFound && !hasCitations && (
        <p className="mt-3 rounded bg-red-50 p-2 text-sm text-red-700">
          Warning: this answer came back without citations and should not be trusted.
        </p>
      )}

      {isFound && hasCitations && (
        <div className="mt-5">
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Sources (click to view evidence)
          </h4>
          <ul className="grid gap-2 md:grid-cols-2">
            {result.citations.map((c, i) => (
              <li key={c.citation_id ?? i}>
                <button
                  onClick={() => onCitationClick(c)}
                  className="w-full rounded-lg border bg-slate-50 p-3 text-left text-sm transition hover:border-blue-400 hover:bg-blue-50"
                >
                  <div className="font-semibold">{c.company}</div>
                  <div className="text-slate-600">{c.report_title}</div>
                  <div className="mt-1 text-xs font-medium text-blue-700">
                    PDF page {c.pdf_page}{c.section ? ` · ${c.section}` : ''}
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}