import {
  BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
  ResponsiveContainer, Legend,
} from 'recharts'
import { COMPANIES, COMPANY_IDS } from '../config'

export default function SegmentChart({ rows }) {
  const segments = [...new Set(rows.map(r => r.segment))]
  const lookup = {}
  rows.forEach(r => { lookup[`${r.company_id}|${r.segment}`] = r })

  const data = segments.map(seg => {
    const row = { segment: seg }
    COMPANY_IDS.forEach(id => { row[id] = lookup[`${id}|${seg}`]?.value ?? null })
    return row
  })

  const incomplete = segments.filter(seg => COMPANY_IDS.some(id => !lookup[`${id}|${seg}`]))
  const unitsDiffer = new Set(rows.map(r => r.unit)).size > 1
  const scopeDiffers = new Set(rows.map(r => r.scope)).size > 1
  const yearsDiffer = new Set(rows.map(r => r.fiscal_year)).size > 1

  function Tip({ active, payload, label }) {
    if (!active || !payload?.length) return null
    return (
      <div className="rounded-lg border bg-white p-3 text-sm shadow-lg">
        <div className="mb-1 font-semibold">{label}</div>
        {payload.map(p => {
          const r = lookup[`${p.dataKey}|${label}`]
          if (!r) return null
          return (
            <div key={p.dataKey} className="mb-1">
              <span style={{ color: COMPANIES[p.dataKey].color }}>●</span>{' '}
              {COMPANIES[p.dataKey].name}: <strong>{r.value}</strong> {r.unit}
              <div className="text-xs text-slate-500">
                {r.source.report_title}, PDF p.{r.source.pdf_page}
              </div>
            </div>
          )
        })}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {(unitsDiffer || scopeDiffers || yearsDiffer || incomplete.length > 0) && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <strong>Comparability warning:</strong>
          {unitsDiffer && ' Units differ.'}
          {scopeDiffers && ' Reporting scope differs.'}
          {yearsDiffer && ' Fiscal years differ.'}
          {incomplete.length > 0 && ` Not every company reports: ${incomplete.join(', ')}.`}
        </div>
      )}
      <div className="h-80">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 16, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="segment" />
            <YAxis />
            <Tooltip content={<Tip />} cursor={{ fill: 'rgba(0,0,0,0.04)' }} />
            <Legend formatter={id => COMPANIES[id]?.name ?? id} />
            {COMPANY_IDS.map(id => (
              <Bar key={id} dataKey={id} fill={COMPANIES[id].color} radius={[6, 6, 0, 0]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}