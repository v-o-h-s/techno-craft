export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function parseError(res: Response): Promise<ApiError> {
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
export function uploadBatch(
  files: File[],
  name: string,
  onProgress: (pct: number) => void,
): Promise<{ batch_id: string; accepted: number; rejected: Rejected[] }> {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    files.forEach((f) => form.append("files", f, f.name))
    if (name.trim()) form.append("name", name.trim())
    const xhr = new XMLHttpRequest()
    xhr.open("POST", "/api/batches")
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
export type BatchStatus = "pending" | "processing" | "completed" | "partial" | "failed"

export interface User {
  id: string
  username: string
  full_name: string | null
  role: string
}

export interface Rejected {
  filename: string
  error: string
}

export interface BatchSummary {
  id: string
  name: string
  status: BatchStatus
  total_files: number
  processed_files: number
  failed_files: number
  created_at: string
  completed_at: string | null
  total_duration_sec: number
  avg_satisfaction: number | null
  negative: number
}

export interface CallRow {
  id: string
  batch_id?: string
  filename: string
  status: CallStatus
  error?: string | null
  duration_sec: number | null
  size_bytes?: number | null
  dominant_language: string | null
  sentiment: Sentiment | null
  sentiment_score?: number | null
  satisfaction?: string | null
  satisfaction_score: number | null
  purpose: string | null
  purpose_detail?: string | null
  summary: string | null
  urgency: string | null
  resolution: string | null
  agent_score?: number | null
  keywords?: string[] | null
  processing_ms?: number | null
  created_at: string
  processed_at?: string | null
  batches?: { name: string } | null
}

export interface BatchInsights {
  stats?: Record<string, unknown>
  error?: string
  headline?: string
  key_findings?: string[]
  top_issues?: { issue: string; calls: number; severity: string }[]
  recommendations?: string[]
  risk_alerts?: string[]
  agent_coaching?: string[]
}

export interface BatchDetail extends Omit<BatchSummary, "total_duration_sec" | "avg_satisfaction" | "negative"> {
  insights: BatchInsights | null
  calls: CallRow[]
}

export interface Segment {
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

export interface CallAnalysis {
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
  transcript: string | null
  stt_engine: string | null
  stt_confidence: number | null
  language_mix: Record<string, number> | null
  emotions: Record<string, number> | null
  action_items: string[] | null
  analysis: CallAnalysis | null
  analysis_model: string | null
  mime_type: string | null
  segments: Segment[]
  batch: { id: string; name: string }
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
    total_batches: number
    total_duration_sec: number
    avg_duration_sec: number | null
    avg_satisfaction: number | null
    satisfaction_rate: number | null
    negative_rate: number | null
    avg_sentiment: number | null
    resolution_rate: number | null
    escalation_rate: number | null
    critical_calls: number
    avg_agent_score: number | null
    avg_processing_ms: number | null
    avg_stt_confidence: number | null
    code_switching_rate: number | null
  }
  sentiment: Dist[]
  satisfaction: Dist[]
  urgency: Dist[]
  resolution: Dist[]
  language: Dist[]
  language_share: Record<string, number | null>
  code_switching: { key: string; count: number }[]
  trajectory: { key: string; count: number }[]
  purposes: {
    key: string
    count: number
    pct: number | null
    avg_satisfaction: number | null
    negative_rate: number | null
    resolution_rate: number | null
    avg_duration_sec: number | null
  }[]
  timeseries: {
    bucket: string
    calls: number
    positive: number
    neutral: number
    negative: number
    avg_satisfaction: number | null
    avg_agent_score: number | null
  }[]
  heatmap: { weekday: number; hour: number; count: number }[]
  keywords: { word: string; count: number }[]
  risk_flags: { key: string; count: number }[]
  emotions: Record<string, number | null>
  satisfaction_histogram: { range: string; count: number }[]
  batches: {
    id: string
    name: string
    created_at: string
    status: BatchStatus
    calls: number
    analyzed: number
    avg_satisfaction: number | null
    negative_rate: number | null
    resolution_rate: number | null
    avg_agent_score: number | null
    critical: number
    top_purpose: string | null
    total_duration_sec: number
  }[]
  attention: (Pick<CallRow, "id" | "filename" | "purpose" | "sentiment" | "satisfaction_score" | "urgency" | "resolution" | "summary" | "created_at"> & { batch_id: string })[]
}
