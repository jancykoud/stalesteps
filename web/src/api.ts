// These types mirror src/stalesteps/models.py and src/stalesteps/web/.
export type Verdict = 'works' | 'discouraged' | 'broken' | 'unverifiable'
export type Opinion = 'confirmed' | 'dismissed'
export type Status = 'running' | 'done' | 'failed'

export interface Finding {
  instruction: { quote: string; claim: string }
  verdict: Verdict
  explanation: string
  evidence: {
    url: string
    location: string
    version: string
    published_on: string | null
  } | null
  evidence_quote: string | null
  rejected_because: string | null
}

export interface Step {
  name: string
  detail: string
  about: string | null
}

export interface Summary {
  id: string
  title: string
  status: Status
  created_at: string
}

export interface Review extends Summary {
  steps: Step[]
  report: {
    tutorial: { url: string | null; text: string; published_on: string | null }
    findings: Finding[]
    invented: { quote: string }[]
  } | null
  error: string | null
  opinions: Record<number, Opinion>
}

export interface Settings {
  ready: boolean
  problem: string | null
}

export class ServerDown extends Error {}

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    throw new ServerDown('The server does not answer.')
  })
  if (!response.ok) {
    const answer = await response.json().catch(() => null)
    const detail = typeof answer?.detail === 'string' ? answer.detail : null
    throw new Error(detail ?? `The server answered ${response.status}.`)
  }
  return response.json()
}

export const api = {
  settings: () => call<Settings>('/settings'),
  reviews: () => call<Summary[]>('/reviews'),
  review: (id: string) => call<Review>(`/reviews/${id}`),
  start: (tutorial: { url: string } | { text: string }) =>
    call<Review>('/reviews', 'POST', tutorial),
  giveOpinion: (id: string, position: number, opinion: Opinion | null) =>
    call<Review>(`/reviews/${id}/opinions/${position}`, 'PUT', { opinion }),
  corrections: (id: string) =>
    call<{ markdown: string | null }>(`/reviews/${id}/corrections`),
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
