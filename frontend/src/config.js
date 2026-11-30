export const COMPANIES = {
  techm:   { name: 'Tech Mahindra', color: '#e11d48' },
  hcltech: { name: 'HCLTech',       color: '#2563eb' },
  wipro:   { name: 'Wipro',         color: '#059669' },
}

export const COMPANY_IDS = Object.keys(COMPANIES)

export const METRIC_LABELS = {
  revenue: 'Revenue',
  revenue_by_geography: 'Revenue by geography',
  operating_margin: 'Operating margin',
  headcount: 'Headcount',
  attrition: 'Attrition',
}

export const NOT_FOUND = 'Not found in the reports.'

// Edit the answerable ones after Member 1 confirms what retrieval handles well.
export const DEMO_QUESTIONS = [
  { text: "What was HCLTech's revenue for the latest fiscal year?", expect: 'answer' },
  { text: "What was Wipro's employee headcount at year end?",       expect: 'answer' },
  { text: "What was Tech Mahindra's attrition rate?",               expect: 'answer' },
  { text: 'What is the weather in Delhi today?',                    expect: 'refuse' },
  { text: "What will Wipro's share price be next year?",            expect: 'refuse' },
]

export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'