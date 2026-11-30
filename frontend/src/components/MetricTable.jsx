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
          {rows.map(r => (
            <tr key={`${r.company_id}-${r.metric}-${r.segment ?? ''}-${r.fiscal_year}`} className="hover:bg-slate-50">
              <td className="p-3 font-medium">{COMPANIES[r.company_id]?.name ?? r.company_id}</td>
              {hasSegment && <td className="p-3">{r.segment}</td>}
              <td className="p-3">{r.value}</td>
              <td className="p-3">{r.unit}</td>
              <td className="p-3">{r.scope}</td>
              <td className="p-3">{r.fiscal_year}</td>
              <td className="p-3">
                {r.source.report_title}, PDF p.{r.source.pdf_page}
                {r.source.printed_page_label && ` (printed: ${r.source.printed_page_label})`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}