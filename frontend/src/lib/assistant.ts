import { parseError } from "@/lib/api"

/** A call an answer can cite as C1, C2… */
export interface Source {
  call_id: string
  label: string
  date: string
}

export interface ChatMessage {
  role: "user" | "assistant"
  content: string
  sources?: Record<string, Source>
  error?: boolean
}

export interface StepEvent {
  type: "step"
  tool: "stats" | "search" | "list" | "call" | string
  args: Record<string, unknown>
}

export type AssistantEvent =
  | { type: "start" }
  | StepEvent
  | { type: "answer"; content: string; sources: Record<string, Source> }
  | { type: "error"; message: string }

/** Sends the conversation and calls onEvent for each server-sent event until the answer arrives. */
export async function streamChat(
  body: { messages: ChatMessage[]; call_id?: string },
  onEvent: (e: AssistantEvent) => void,
  signal?: AbortSignal,
) {
  const res = await fetch("/api/assistant/chat", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      call_id: body.call_id,
      messages: body.messages.filter((m) => !m.error).map(({ role, content, sources }) => ({ role, content, sources })),
    }),
    signal,
  })
  if (res.status === 401) window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`
  if (!res.ok || !res.body) throw await parseError(res)

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let cut
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, cut)
      buffer = buffer.slice(cut + 2)
      const data = chunk
        .split("\n")
        .filter((l) => l.startsWith("data: "))
        .map((l) => l.slice(6))
        .join("\n")
      if (data) onEvent(JSON.parse(data) as AssistantEvent)
    }
  }
}

const CITE = /\[(C\d+(?:#\d+)?(?:\s*,\s*C\d+(?:#\d+)?)*)\]/g

/**
 * Turns [C1] / [C2#14] citations into markdown links to the call (and line), numbered
 * 1, 2, 3… in the order the answer cites them. Single line breaks become hard breaks so a
 * Darija quote and its translation on the next line each get their own direction.
 */
export function linkCitations(content: string, sources: Record<string, Source> = {}) {
  const order: string[] = []
  const md = content
    .replace(CITE, (_, inner: string) =>
      inner
        .split(/\s*,\s*/)
        .map((r) => {
          const [ref, line] = r.split("#")
          const s = sources[ref]
          if (!s) return `[${r}]`
          if (!order.includes(ref)) order.push(ref)
          const title = `${s.label}${line ? ` · #${line}` : ""}`.replace(/"/g, "'")
          return `[${order.indexOf(ref) + 1}](/calls/${s.call_id}${line ? `?seg=${line}` : ""} "${title}")`
        })
        .join(""),
    )
    .replace(/([^\n])\n(?=[^\n])/g, "$1  \n")
  return { md, cited: order }
}
