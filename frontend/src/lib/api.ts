/**
 * Typed API client — all calls to the backend go through here.
 * Base URL comes from VITE_API_BASE_URL (default: "" = same origin).
 */

const BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export type Language = 'en' | 'hi' | 'te'

export type CallStatus =
  | 'Converted'
  | 'Interested'
  | 'Follow-up Required'
  | 'Not Interested'
  | 'Demo Requested'
  | 'No Response'

export interface StartCallResponse {
  call_id: string
  greeting_text: string
  greeting_audio_base64: string
  audio_mime: string
}

export interface TurnResponse {
  bot_text: string
  bot_audio_base64: string
  audio_mime: string
  should_end: boolean
  degraded?: boolean
  error?: string | null
}

export interface EndCallResponse {
  call_id: string
  summary: string
  requirements: string[]
  objections: string[]
  next_steps: string[]
  status: CallStatus
  recording_url: string
}

export interface CallListItem {
  id: string
  created_at: string
  language: Language
  duration_seconds: number | null
  status: CallStatus | null
  summary: string | null
}

export interface MessageItem {
  role: 'bot' | 'customer'
  text: string
  timestamp: string
}

export interface CallDetail extends CallListItem {
  requirements: string[] | null
  objections: string[] | null
  next_steps: string[] | null
  recording_url: string | null
  transcript: MessageItem[]
}

export interface ProductInfo {
  name: string
  tagline: string
  description: string
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(detail?.detail ?? `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  health: () => request<{ status: string; storage: string; tts_provider: string }>('/api/health'),

  product: () => request<ProductInfo>('/api/product'),

  startCall: (language: Language, consent: boolean) =>
    request<StartCallResponse>('/api/calls/start', {
      method: 'POST',
      body: JSON.stringify({ language, consent }),
    }),

  turn: (callId: string, userText: string) =>
    request<TurnResponse>(`/api/calls/${callId}/turn`, {
      method: 'POST',
      body: JSON.stringify({ user_text: userText }),
    }),

  endCall: (callId: string, recording: Blob, durationSeconds: number) => {
    const form = new FormData()
    form.append('recording', recording, 'call.webm')
    form.append('duration_seconds', String(durationSeconds))
    return fetch(`${BASE}/api/calls/${callId}/end`, {
      method: 'POST',
      body: form,
    }).then(async res => {
      if (!res.ok) {
        const d = await res.json().catch(() => ({ detail: res.statusText }))
        throw new Error(d?.detail ?? `HTTP ${res.status}`)
      }
      return res.json() as Promise<EndCallResponse>
    })
  },

  listCalls: () => request<CallListItem[]>('/api/calls'),

  getCall: (id: string) => request<CallDetail>(`/api/calls/${id}`),
}
