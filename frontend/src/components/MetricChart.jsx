import {
  BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
  ResponsiveContainer, Cell, LabelList,
} from 'recharts'
import { COMPANIES, COMPANY_IDS } from '../config'

function SourceTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  return (
    <div className="rounded-lg border bg-white p-3 text-sm shadow-lg">
      <div className="font-semibold">{d.name}</div>
      <div>{d.value} {d.unit} ({d.scope})</div>
      <div className="mt-1 text-slate-600">{d.source.report_title}</div>
      <div className="text-slate-600">PDF page {d.source.pdf_page}</div>
    </div>
  )
}

export default function MetricChart({ rows }) {
  const missing = COMPANY_IDS.filter(id => !rows.find(r => r.company_id === id))
  if (missing.length) {
    return (
      <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
        Waiting for data for: {missing.map(id => COMPANIES[id].name).join(', ')}.
      </p>
    )
  }

  const data = COMPANY_IDS.map(id => {
    const r = rows.find(x => x.company_id === id)
    return { ...r, name: COMPANIES[id].name, color: COMPANIES[id].color }
  })

  const unitsDiffer = new Set(data.map(d => d.unit)).size > 1
  const scopeDiffers = new Set(data.map(d => d.scope)).size > 1
  const yearsDiffer = new Set(data.map(d => d.fiscal_year)).size > 1

  return (
    <div className="space-y-4">
      {(unitsDiffer || scopeDiffers || yearsDiffer) && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <strong>Comparability warning:</strong>
          {unitsDiffer && ' Units differ.'}
          {scopeDiffers && ' Reporting scope differs.'}
          {yearsDiffer && ' Fiscal years differ.'} Check the source cards below before comparing.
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
        {data.map(d => (
          <div key={d.company_id} className="rounded-xl border-t-4 bg-slate-50 p-4" style={{ borderColor: d.color }}>
            <div className="text-sm font-semibold text-slate-700">{d.name}</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              {d.value} <span className="text-sm font-normal text-slate-500">{d.unit}</span>
            </div>
            <div className="mt-2 text-xs text-slate-500">
              {d.scope} · {d.fiscal_year}
            </div>
            <div className="mt-2 inline-block rounded bg-white px-2 py-1 text-xs text-slate-700 shadow-sm">
              Source: PDF p.{d.source.pdf_page}
              {d.source.printed_page_label && ` (printed ${d.source.printed_page_label})`}
            </div>
            <div className="mt-1 text-xs text-slate-500">{d.source.report_title}</div>
          </div>
        ))}
      </div>
    </div>
  )
}