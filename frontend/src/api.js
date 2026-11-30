import { USE_MOCK } from './config'
import { mockMetrics, mockAsk } from './mock/mockData'

async function request(url, options) {
  const res = await fetch(url, options)
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const errBody = await res.json()
      if (errBody?.detail) message = errBody.detail
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message)
  }
  return res.json()
}

export async function getMetrics() {
  if (USE_MOCK) return mockMetrics()
  return request('/api/metrics')
}

export async function getComparison(metric) {
  if (USE_MOCK) return null
  return request(`/api/comparison?metric=${encodeURIComponent(metric)}`)
}

export async function askQuestion(question) {
  if (USE_MOCK) return mockAsk(question)
  const data = await request('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
  return {
    ...data,
    found: data.status !== 'not_found',
  }
}