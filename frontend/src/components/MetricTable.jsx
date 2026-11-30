import { COMPANIES } from '../config'

export default function MetricTable({ rows }) {
  const hasSegment = rows.some(r => r.segment)
  const headers = ['Company', ...(hasSegment ? ['Segment'] : []), 'Value', 'Unit', 'Scope', 'Fiscal year', 'Source']

  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>{headers.map(h => <th key={h} className="p-3">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y">
          {rows.map(r => {
            const reportTitle = r.report_title ?? r.source?.report_title ?? 'Annual Report'
            const pdfPage = r.pdf_page ?? r.source?.pdf_page
            const printedLabel = r.source?.printed_page_label
            return (
              <tr key={`${r.company_id}-${r.metric}-${r.segment ?? ''}-${r.fiscal_year}`} className="hover:bg-slate-50">
                <td className="p-3 font-medium">{COMPANIES[r.company_id]?.name ?? r.company_id}</td>
                {hasSegment && <td className="p-3">{r.segment}</td>}
                <td className="p-3">{r.value !== null && r.value !== undefined ? r.value : 'null'}</td>
                <td className="p-3">{r.unit}</td>
                <td className="p-3">{r.scope}</td>
                <td className="p-3">{r.fiscal_year}</td>
                <td className="p-3">
                  {pdfPage ? (
                    <a
                      href={`/api/reports/${r.company_id}#page=${pdfPage}`}
                      target="_blank"
                      rel="noreferrer"
                      className="text-blue-700 hover:underline"
                    >
                      {reportTitle}, PDF p.{pdfPage}
                    </a>
                  ) : (
                    <span>{reportTitle} (page N/A)</span>
                  )}
                  {printedLabel && ` (printed: ${printedLabel})`}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}