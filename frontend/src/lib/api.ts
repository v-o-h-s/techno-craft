export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

export async function parseError(res: Response): Promise<ApiError> {
  let detail: unknown = null
  let message = `Request failed (${res.status})`
  try {
    const body = await res.json()
    detail = body?.detail
    if (typeof detail === "string") message = detail
    else if (detail && typeof detail === "object" && "message" in detail) message = String((detail as { message: string }).message)
    else if (Array.isArray(detail) && detail[0]?.msg) message = detail[0].msg
  } catch {}
  if (res.status === 502 || res.status === 504 || res.status === 500 && !detail)
    message = "The Spectral API is not reachable. Is the backend running?"
  return new ApiError(res.status, message, detail)
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { credentials: "include", ...init })
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
    window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`
  }
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

export const fetcher = <T,>(path: string) => api<T>(path)

export function postJson<T>(path: string, body?: unknown) {
  return api<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

/** Upload with progress, which fetch() can't report. */
export function uploadCalls(
  files: File[],
  onProgress: (pct: number) => void,
): Promise<{ call_ids: string[]; accepted: number; rejected: Rejected[] }> {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    files.forEach((f) => form.append("files", f, f.name))
    const xhr = new XMLHttpRequest()
    xhr.open("POST", "/api/calls")
    xhr.withCredentials = true
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100))
    xhr.onload = () => {
      let body: { detail?: string | { message?: string } } | null = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {}
      if (xhr.status >= 200 && xhr.status < 300) return resolve(body as never)
      const d = body?.detail
      const msg = typeof d === "string" ? d : (d?.message ?? `Upload failed (${xhr.status})`)
      reject(new ApiError(xhr.status, msg, d))
    }
    xhr.onerror = () => reject(new ApiError(0, "Network error — the Spectral API is not reachable."))
    xhr.send(form)
  })
}

// ---- Types -----------------------------------------------------------------

export type Sentiment = "positive" | "neutral" | "negative"
export type CallStatus = "queued" | "transcribing" | "analyzing" | "done" | "failed"

export interface User {
  id: string
  username: string
  full_name: string | null
  role: string
  company_id: string | null
  company_role: "owner" | "member" | null
  company: Company | null
}

export interface Category {
  key: string
  /** Set for categories the company typed itself; preset ones are translated by key. */
  label?: string
}

export interface Company {
  id: string
  name: string
  industry: string
  country: string | null
  languages: string[]
  description: string | null
  support_line: string | null
  has_logo: boolean
  logo_version: string | null
  categories: Category[]
  created_at: string
}

export interface CompanyPresets {
  default_industry: string
  default_languages: string[]
  languages: string[]
  industries: { key: string; categories: string[] }[]
}

export interface Rejected {
  filename: string
  error: string
}

export interface CallRow {
  id: string
  filename: string
  status: CallStatus
  error?: string | null
  duration_sec: number | null
  size_bytes?: number | null
  dominant_language: string | null
  sentiment: Sentiment | null
  sentiment_score?: number | null
  purpose: string | null
  purpose_detail?: string | null
  summary: string | null
  summary_fr?: string | null
  summary_ar?: string | null
  intent: string | null
  agent_score?: number | null
  keywords?: string[] | null
  processing_ms?: number | null
  created_at: string
  processed_at?: string | null
  /** "api" when the company's own system sent it through /v1/calls. */
  source?: "upload" | "api" | null
  external_id?: string | null
  /** With a search query: transcript lines containing it (up to 3) and how many there are. */
  matches?: TranscriptMatch[]
  match_count?: number
}

export interface TranscriptMatch {
  idx: number
  speaker: string
  start_sec: number | null
  text: string
  translation_en: string | null
}

export interface Finding {
  text: Record<"en" | "fr" | "ar", string>
  segment: number | null
  quote: string
  redacted_quote?: string
}
export type Findings = Record<string, Finding>

export interface Segment {
  timing?: "estimated" | "chunk" | "reviewed" | "provider"
  id: number
  idx: number
  speaker: string
  start_sec: number | null
  end_sec: number | null
  text: string
  language: string | null
  sentiment: Sentiment | null
  translation_en: string | null
}

export interface LocalizedCallAnalysis {
  summary: string
  purpose_detail: string
  action_items: string[]
  agent_feedback: string
  keywords: string[]
  topics: string[]
}

export interface CallAnalysis {
  finding_labels?: Record<string, string>
  classifications?: { key: string; label: string; value: string | null }[]
  findings?: Findings
  review?: { revision: number; findings_stale?: boolean; source: string | null; findings?: Findings; notes?: string; reviewer?: string; approved_at?: string | null }
  asr_correction?: { model: string; original_transcript: string; corrected_segments: number }
  localized?: Partial<Record<"en" | "fr" | "ar", LocalizedCallAnalysis>>
  code_switching?: string
  sentiment_trajectory?: string
  topics?: string[]
  risk_flags?: string[]
  agent_feedback?: string
  customer_entities?: {
    location?: string | null
    reference_number?: string | null
    amount_da?: number | null
    deadline?: string | null
  }
}

export interface CallDetail extends CallRow {
  playback_lead_in?: number
  transcript: string | null
  stt_engine: string | null
  stt_confidence: number | null
  language_mix: Record<string, number> | null
  action_items: string[] | null
  analysis: CallAnalysis | null
  analysis_model: string | null
  mime_type: string | null
  segments: Segment[]
}

export interface Dist {
  key: string
  count: number
  pct: number | null
}

export interface Analytics {
  kpis: {
    total_calls: number
    analyzed_calls: number
    failed_calls: number
    in_progress: number
    total_duration_sec: number
    avg_duration_sec: number | null
    negative_rate: number | null
    avg_sentiment: number | null
    complaint_rate: number | null
    avg_agent_score: number | null
  }
  sentiment: Dist[]
  intent: Dist[]
  trajectory: { key: string; count: number }[]
  purposes: {
    key: string
    count: number
    pct: number | null
    negative_rate: number | null
    avg_duration_sec: number | null
    avg_agent_score: number | null
  }[]
  timeseries: {
    bucket: string
    calls: number
    positive: number
    neutral: number
    negative: number
    avg_agent_score: number | null
  }[]
  keywords: { word: string; count: number; labels?: Partial<Record<"fr" | "ar", string>> }[]
  risk_flags: { key: string; count: number }[]
}

export interface ApiKey {
  id: string
  name: string
  prefix: string
  created_at: string
  last_used_at: string | null
  /** Only present in the response that created the key. */
  key?: string
}

export interface WebhookDelivery {
  id: number
  call_id: string | null
  event: string
  status_code: number | null
  error: string | null
  attempts: number
  duration_ms: number | null
  created_at: string
}

export interface WebhookConfig {
  url: string | null
  secret: string | null
  deliveries: WebhookDelivery[]
}
