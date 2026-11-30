import { USE_MOCK } from './config'
import { mockMetrics, mockAsk } from './mock/mockData'

async function request(url, options) {
  const res = await fetch(url, options)
  if (!res.ok) throw new Error(`Request failed (${res.status})`)
  return res.json()
}

export async function getMetrics() {
  if (USE_MOCK) return mockMetrics()
  return request('/api/metrics')
}

export async function askQuestion(question) {
  if (USE_MOCK) return mockAsk(question)
  return request('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
}