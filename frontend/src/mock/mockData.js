const src = (company, page) => ({
  report_title: `MOCK - ${company} Annual Report`,
  pdf_page: page,
  printed_page_label: null,
})

const BASE = {
  revenue:          { techm: 100, hcltech: 200, wipro: 150, unit: 'MOCK UNIT' },
  operating_margin: { techm: 10,  hcltech: 20,  wipro: 17,  unit: 'MOCK %' },
  headcount:        { techm: 900, hcltech: 2000, wipro: 1500, unit: 'MOCK people' },
  attrition:        { techm: 12,  hcltech: 13,  wipro: 14,   unit: 'MOCK %' },
}
const NAMES = { techm: 'Tech Mahindra', hcltech: 'HCLTech', wipro: 'Wipro' }

export async function mockMetrics() {
  await new Promise(r => setTimeout(r, 300))
  const metrics = []
  let page = 1
  for (const [metric, b] of Object.entries(BASE)) {
    for (const id of ['techm', 'hcltech', 'wipro']) {
      metrics.push({
        company_id: id, metric, fiscal_year: 'MOCK',
        value: b[id], unit: b.unit, scope: 'consolidated',
        source: src(NAMES[id], page++),
      })
    }
  }

    const GEO = {
    'North America': { techm: 50, hcltech: 110, wipro: 80 },
    'Europe':        { techm: 30, hcltech: 60,  wipro: 45 },
    'Rest of World': { techm: 20, hcltech: 30,  wipro: 25 },
  }
  for (const [segment, vals] of Object.entries(GEO)) {
    for (const id of ['techm', 'hcltech', 'wipro']) {
      metrics.push({
        company_id: id, metric: 'revenue_by_geography', segment,
        fiscal_year: 'MOCK', value: vals[id], unit: 'MOCK UNIT',
        scope: 'consolidated', source: src(NAMES[id], page++),
      })
    }
  }
  return { metrics }
}



export async function mockAsk(question) {
  await new Promise(r => setTimeout(r, 500))
  const q = question.toLowerCase()
  if (q.includes('weather') || q.includes('share price')) {
    return { answer: 'Not found in the reports.', found: false, citations: [] }
  }
  return {
    answer: 'MOCK ANSWER: this is placeholder text, not from any report.',
    found: true,
    citations: [
      { company: 'MOCK', report_title: 'MOCK Report', pdf_page: 1, printed_page_label: null, snippet: 'Placeholder snippet.' },
    ],
  }
}