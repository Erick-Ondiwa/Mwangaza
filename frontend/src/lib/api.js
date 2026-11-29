const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const TOKEN_KEY = 'sacco_access_token'

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY)
}

export async function request(path, options = {}) {
  const headers = new Headers(options.headers || {})
  const token = options.token === false ? null : getToken()

  if (token) headers.set('Authorization', `Bearer ${token}`)

  let body = options.body
  if (body && !(body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(body)
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      body,
    })
  } catch {
    throw new Error(`Could not reach the API at ${API_BASE_URL}. Check the backend and its CORS settings.`)
  }

  const contentType = response.headers.get('content-type') || ''
  const payload = contentType.includes('application/json')
    ? await response.json()
    : await response.text()

  if (!response.ok) {
    if (response.status === 401 && token) clearToken()
    const message = typeof payload === 'object' && payload?.detail
      ? payload.detail
      : `Request failed (${response.status}).`
    const error = new Error(message)
    error.status = response.status
    throw error
  }

  return {
    data: payload,
    auditId: response.headers.get('x-audit-id'),
    asOf: response.headers.get('x-as-of'),
  }
}

const query = (params) => {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const api = {
  login: (credentials) => request('/api/v1/auth/login', { method: 'POST', body: credentials, token: false }),
  me: () => request('/api/v1/auth/me'),
  branches: () => request('/api/v1/branches'),
  summary: (branchId) => request(`/api/v1/portfolio/summary${query({ branch_id: branchId })}`),
  repaymentTrends: (branchId, months = 12) => request(`/api/v1/analytics/repayment-trends${query({ branch_id: branchId, months })}`),
  atRisk: (branchId, riskBand, limit = 100) => request(`/api/v1/analytics/at-risk${query({ branch_id: branchId, risk_band: riskBand, limit })}`),
  loans: (branchId, status = null, limit = 100, offset = 0) => request(`/api/v1/loans${query({ branch_id: branchId, status, limit, offset })}`),
  loan: (loanId) => request(`/api/v1/loans/${loanId}`),
  collectionActions: (loanId) => request(`/api/v1/loans/${loanId}/collection-actions`),
  createCollectionAction: (loanId, payload) => request(`/api/v1/loans/${loanId}/collection-actions`, { method: 'POST', body: payload }),
  recordRepayment: (loanId, payload) => request(`/api/v1/loans/${loanId}/repayments`, { method: 'POST', body: payload }),
  ask: (question) => request('/api/v1/assistant/ask', { method: 'POST', body: { question } }),
  importCsv: (entity, file) => {
    const body = new FormData()
    body.append('file', file)
    return request(`/api/v1/imports/${entity}`, { method: 'POST', body })
  },
  recomputeRisk: () => request('/api/v1/analytics/risk/recompute', { method: 'POST' }),
  members: (search = '') => request(`/api/v1/members${query({ search, limit: 100 })}`),
  createMember: (payload) => request('/api/v1/members', { method: 'POST', body: payload }),
  createLoan: (payload) => request('/api/v1/loans', { method: 'POST', body: payload }),
  createBranch: (payload) => request('/api/v1/branches', { method: 'POST', body: payload }),
  createUser: (payload) => request('/api/v1/admin/users', { method: 'POST', body: payload }),
}

export { API_BASE_URL }
