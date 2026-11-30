import {
  BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
  ResponsiveContainer, Cell, LabelList,
} from 'recharts'
import { COMPANIES, COMPANY_IDS } from '../config'

function SourceTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  const reportTitle = d.report_title ?? d.source?.report_title ?? 'Annual Report'
  const pdfPage = d.pdf_page ?? d.source?.pdf_page
  return (
    <div className="rounded-lg border bg-white p-3 text-sm shadow-lg">
      <div className="font-semibold">{d.name}</div>
      <div>{d.value !== null && d.value !== undefined ? `${d.value} ${d.unit}` : 'Not disclosed (null)'} ({d.scope})</div>
      <div className="mt-1 text-slate-600">{reportTitle}</div>
      <div className="text-slate-600">{pdfPage ? `PDF page ${pdfPage}` : 'PDF page N/A'}</div>
    </div>
  )
}

export default function MetricChart({ rows, comparison }) {
  const data = COMPANY_IDS.map(id => {
    const r = rows.find(x => x.company_id === id)
    if (!r) {
      return {
        company_id: id,
        name: COMPANIES[id].name,
        color: COMPANIES[id].color,
        value: null,
        unit: rows[0]?.unit ?? '',
        scope: 'Not reported',
        fiscal_year: rows[0]?.fiscal_year ?? '',
        report_title: 'No record for this metric',
        pdf_page: null,
        source_excerpt: null,
      }
    }
    return { ...r, name: COMPANIES[id].name, color: COMPANIES[id].color }
  })

  const present = data.filter(d => d.value !== null && d.value !== undefined)
  const unitsDiffer = new Set(present.map(d => d.unit)).size > 1
  const scopeDiffers = new Set(present.map(d => d.scope)).size > 1
  const yearsDiffer = new Set(present.map(d => d.fiscal_year)).size > 1
  const missingValues = data.filter(d => d.value === null || d.value === undefined)

  return (
    <div className="space-y-4">
      {(unitsDiffer || scopeDiffers || yearsDiffer || missingValues.length > 0 || comparison?.comparability_notes) && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <strong>{comparison && !comparison.comparable ? 'Comparability warning:' : 'Comparability note:'}</strong>
          {unitsDiffer && ' Units differ.'}
          {scopeDiffers && ' Reporting scope differs.'}
          {yearsDiffer && ' Fiscal years differ.'}
          {comparison?.comparability_notes
            ? ` ${comparison.comparability_notes}`
            : ' Check the source cards below before comparing.'}
        </div>
      )}

      <div className="h-80">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 24, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="name" />
            <YAxis />
            <Tooltip content={<SourceTooltip />} cursor={{ fill: 'rgba(0,0,0,0.04)' }} />
            <Bar dataKey="value" radius={[8, 8, 0, 0]}>
              {data.map(d => <Cell key={d.company_id} fill={d.color} />)}
              <LabelList dataKey="value" position="top" className="text-sm font-semibold" />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {data.map(d => {
          const reportTitle = d.report_title ?? d.source?.report_title
          const pdfPage = d.pdf_page ?? d.source?.pdf_page
          const printedLabel = d.source?.printed_page_label
          const pdfUrl = d.pdf_url ?? (pdfPage ? `/api/reports/${d.company_id}#page=${pdfPage}` : null)
          return (
            <div key={d.company_id} className="rounded-xl border-t-4 bg-slate-50 p-4" style={{ borderColor: d.color }}>
              <div className="text-sm font-semibold text-slate-700">{d.name}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {d.value !== null && d.value !== undefined ? (
                  <>
                    {d.value.toLocaleString()} <span className="text-sm font-normal text-slate-500">{d.unit}</span>
                  </>
                ) : (
                  <span className="text-base font-medium text-slate-500">Not disclosed (null)</span>
                )}
              </div>
              <div className="mt-2 text-xs text-slate-500">
                {d.scope} · {d.fiscal_year}
              </div>
              {pdfUrl ? (
                <a
                  href={pdfUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-2 inline-block rounded bg-white px-2 py-1 text-xs font-medium text-blue-700 shadow-sm hover:bg-blue-50"
                >
                  Source: PDF p.{pdfPage}
                  {printedLabel && ` (printed ${printedLabel})`}
                </a>
              ) : (
                <div className="mt-2 inline-block rounded bg-white px-2 py-1 text-xs text-slate-500 shadow-sm">
                  Source page not available
                </div>
              )}
              {reportTitle && <div className="mt-1 text-xs text-slate-500">{reportTitle}</div>}
              {d.source_excerpt && <div className="mt-1 text-xs italic text-slate-600">"{d.source_excerpt}"</div>}
            </div>
          )
        })}
      </div>
    </div>
  )
}