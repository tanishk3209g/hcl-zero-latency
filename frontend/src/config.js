export const COMPANIES = {
  techm:   { name: 'Tech Mahindra', color: '#e11d48' },
  hcltech: { name: 'HCLTech',       color: '#2563eb' },
  wipro:   { name: 'Wipro',         color: '#059669' },
}

export const COMPANY_IDS = Object.keys(COMPANIES)

export const METRIC_LABELS = {
  revenue: 'Revenue (INR Cr)',
  operating_margin: 'Operating Margin (%)',
  net_profit: 'Net Profit (INR Cr)',
  pat_margin: 'PAT Margin (%)',
  ebit: 'EBIT (INR Cr)',
  revenue_growth: 'Revenue Growth (%)',
  revenue_usd: 'Revenue (USD Mn)',
  total_employees: 'Headcount',
  attrition_rate: 'Attrition Rate (%)',
  free_cash_flow: 'Free Cash Flow (INR Cr)',
  operating_cash_flow: 'Operating Cash Flow (INR Cr)',
  new_deal_tcv: 'New Deal TCV (USD Mn)',
  net_worth: 'Net Worth (INR Cr)',
  geo_usa_share: 'USA Revenue Share (%)',
  eps_basic: 'Basic EPS (INR)',
  eps_diluted: 'Diluted EPS (INR)',
  dividend_per_share: 'Dividend / Share (INR)',
}

export const NOT_FOUND = 'Not found in the reports.'

export const DEMO_QUESTIONS = [
  { text: 'Compare the FY26 consolidated revenue of Tech Mahindra, HCLTech, and Wipro.', expect: 'answer' },
  { text: 'What did HCLTech report for consolidated revenue and PAT in FY26?', expect: 'answer' },
  { text: 'What AI initiatives does Wipro describe in its FY26 annual report?', expect: 'answer' },
  { text: 'What will the share price of these companies be next year?', expect: 'refuse' },
  { text: 'Which of these companies will report the highest revenue in FY2030?', expect: 'refuse' },
]

// Disabled by default for production/demo so an untracked frontend/.env cannot silently turn on mock data.
export const USE_MOCK = false