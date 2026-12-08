export const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api').replace(/\/$/, '')

export type Source = {
  id: string
  title: string
  kind: string
  reference: string | null
  created_at: string
}

export type Memory = {
  id: string
  entity_id: string
  subject: string
  attribute: string
  value: string
  context: string | null
  source_ids: string[]
  confidence: number
  status: 'ACTIVE' | 'SUPERSEDED' | 'DISPUTED' | 'REJECTED'
  valid_from: string | null
  valid_until: string | null
  created_at: string
  updated_at: string
}

export async function api<T>(path: string, body?: unknown, timeoutMs = 15000, method = body === undefined ? 'GET' : 'POST'): Promise<T> {
  let response: Response
  try {
    response = await fetch(apiBase + path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch {
    throw new Error('Could not reach the API. Check the backend connection and refresh.')
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    if (Array.isArray(detail)) {
      throw new Error(detail.map(e => [e.loc?.slice(1).join('.'), e.msg].filter(Boolean).join(' — ')).join('. '))
    }
    throw new Error(typeof detail === 'string' ? detail : 'Request failed (HTTP ' + response.status + ').')
  }
  return response.json()
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'The request could not be completed.'
}
