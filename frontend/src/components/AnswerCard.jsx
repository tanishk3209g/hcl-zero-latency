export default function AnswerCard({ result, onCitationClick }) {
  const hasCitations = result.citations?.length > 0

  return (
    <div className="rounded-xl border bg-white p-5 shadow-sm">
      <span
        className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${
          result.found ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
        }`}
      >
        {result.found ? 'Grounded answer' : 'Not answerable from the reports'}
      </span>

      <p className={`mt-3 leading-relaxed ${result.found ? 'text-slate-900' : 'font-semibold text-slate-700'}`}>
        {result.answer}
      </p>

      {result.found && !hasCitations && (
        <p className="mt-3 rounded bg-red-50 p-2 text-sm text-red-700">
          Warning: this answer came back without citations and should not be trusted.
        </p>
      )}

      {result.found && hasCitations && (
        <div className="mt-5">
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Sources (click to view evidence)
          </h4>
          <ul className="grid gap-2 md:grid-cols-2">
            {result.citations.map((c, i) => (
              <li key={i}>
                <button
                  onClick={() => onCitationClick(c)}
                  className="w-full rounded-lg border bg-slate-50 p-3 text-left text-sm transition hover:border-blue-400 hover:bg-blue-50"
                >
                  <div className="font-semibold">{c.company}</div>
                  <div className="text-slate-600">{c.report_title}</div>
                  <div className="mt-1 text-xs font-medium text-blue-700">PDF page {c.pdf_page}</div>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}