"use client"

import { ArrowUp, ChartColumnBig, Check, Copy, FileText, ListFilter, Plus, Search, Square } from "lucide-react"
import Link from "next/link"
import { Children, isValidElement, useEffect, useRef, useState, type ReactNode } from "react"
import ReactMarkdown, { type Components } from "react-markdown"
import remarkGfm from "remark-gfm"

import { ShimmeringText } from "@/components/ui/shimmering-text"
import { useI18n } from "@/i18n/provider"
import { ApiError } from "@/lib/api"
import { linkCitations, streamChat, type ChatMessage, type Source, type StepEvent } from "@/lib/assistant"
import { cn } from "@/lib/utils"

function load(key: string): ChatMessage[] {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as ChatMessage[]) : []
  } catch {
    return []
  }
}

/**
 * Chat with the Spectral assistant. The conversation is kept in this browser under
 * `storageKey`; with `callId` the assistant focuses on that call.
 * Render it client-only (next/dynamic with ssr: false) since it reads localStorage on mount.
 */
export function AssistantChat({
  storageKey,
  callId,
  suggestions,
  emptyTitle,
  placeholder,
  className,
}: {
  storageKey: string
  callId?: string
  suggestions: string[]
  emptyTitle: string
  placeholder: string
  className?: string
}) {
  const { t } = useI18n()
  const [messages, setMessages] = useState<ChatMessage[]>(() => load(storageKey))
  const [steps, setSteps] = useState<StepEvent[]>([])
  const [busy, setBusy] = useState(false)
  const [input, setInput] = useState("")
  const abort = useRef<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(messages.slice(-40)))
    } catch {}
  }, [messages, storageKey])

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" })
  }, [messages, steps])

  async function send(text: string) {
    const question = text.trim()
    if (!question || busy) return
    const history = [...messages, { role: "user" as const, content: question }]
    setMessages(history)
    setInput("")
    setSteps([])
    setBusy(true)
    const ctrl = new AbortController()
    abort.current = ctrl
    let finished = false
    try {
      await streamChat(
        { messages: history, call_id: callId },
        (e) => {
          if (e.type === "step") setSteps((s) => [...s, e])
          else if (e.type === "answer") setMessages((m) => [...m, { role: "assistant", content: e.content, sources: e.sources }])
          else if (e.type === "error") setMessages((m) => [...m, { role: "assistant", content: e.message, error: true }])
          if (e.type === "answer" || e.type === "error") finished = true
        },
        ctrl.signal,
      )
      // The connection closed before an answer, e.g. the server restarted.
      if (!finished && !ctrl.signal.aborted) setMessages((m) => [...m, { role: "assistant", content: t("assistant.error"), error: true }])
    } catch (err) {
      // API errors carry a readable message; a dropped connection only says "network error".
      if (!ctrl.signal.aborted)
        setMessages((m) => [...m, { role: "assistant", content: err instanceof ApiError ? err.message : t("assistant.error"), error: true }])
    } finally {
      setBusy(false)
      setSteps([])
      abort.current = null
    }
  }

  function reset() {
    abort.current?.abort()
    setMessages([])
  }

  return (
    <div className={cn("flex min-h-0 flex-col", className)}>
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        {!messages.length ? (
          <div className="flex h-full flex-col justify-end gap-4 pb-4">
            <p className="text-lg font-medium">{emptyTitle}</p>
            <div className="flex flex-wrap gap-2">
              {suggestions.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  dir="auto"
                  className="hover:bg-gray-alpha-100 rounded-xl border border-gray-alpha-200 px-3 py-2 text-start text-[13px]"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-6 pb-4">
            {messages.map((m, i) =>
              m.role === "user" ? (
                <p key={i} dir="auto" className="bg-gray-alpha-100 max-w-[85%] self-end rounded-2xl px-3.5 py-2 text-[14px] whitespace-pre-wrap">
                  {m.content}
                </p>
              ) : (
                <Answer key={i} message={m} />
              ),
            )}
            {busy && <Steps steps={steps} />}
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          send(input)
        }}
        className="focus-within:border-gray-alpha-400 mt-2 flex items-end gap-2 rounded-2xl border border-gray-alpha-200 p-2"
      >
        {!!messages.length && (
          <button
            type="button"
            onClick={reset}
            title={t("assistant.newChat")}
            aria-label={t("assistant.newChat")}
            className="text-muted-foreground hover:bg-gray-alpha-100 grid size-8 shrink-0 place-items-center rounded-lg"
          >
            <Plus className="size-4" />
          </button>
        )}
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send(input)
            }
          }}
          rows={1}
          dir="auto"
          placeholder={placeholder}
          className="max-h-40 min-h-8 flex-1 resize-none bg-transparent px-1.5 py-1.5 text-[14px] outline-none [field-sizing:content]"
        />
        {busy ? (
          <button
            type="button"
            onClick={() => abort.current?.abort()}
            aria-label={t("assistant.stop")}
            className="bg-foreground text-background grid size-8 shrink-0 place-items-center rounded-lg"
          >
            <Square className="size-3 fill-current" />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!input.trim()}
            aria-label={t("assistant.send")}
            className="bg-foreground text-background grid size-8 shrink-0 place-items-center rounded-lg disabled:opacity-30"
          >
            <ArrowUp className="size-4" />
          </button>
        )}
      </form>
    </div>
  )
}

const STEP_ICONS = { stats: ChartColumnBig, search: Search, list: ListFilter, call: FileText }

function Steps({ steps }: { steps: StepEvent[] }) {
  const { t } = useI18n()
  const label = (s: StepEvent) =>
    s.tool === "search"
      ? t("assistant.stepSearch", { q: String(s.args.query ?? "") })
      : s.tool === "call"
        ? t("assistant.stepCall", { ref: String(s.args.ref ?? "") })
        : s.tool === "list"
          ? t("assistant.stepList")
          : t("assistant.stepStats")
  return (
    <ul className="flex flex-col gap-1.5 text-[13px]">
      {steps.map((s, i) => {
        const Icon = STEP_ICONS[s.tool as keyof typeof STEP_ICONS] ?? Search
        return (
          <li key={i} className="text-muted-foreground flex items-center gap-2">
            <Icon className="size-3.5 shrink-0" />
            <span dir="auto" className="truncate">{label(s)}</span>
          </li>
        )
      })}
      <li>
        <ShimmeringText text={t("assistant.thinking")} className="text-[13px]" />
      </li>
    </ul>
  )
}

function Answer({ message }: { message: ChatMessage }) {
  const { t } = useI18n()
  const [copied, setCopied] = useState(false)
  if (message.error)
    return <p className="bg-negative-soft text-negative rounded-xl px-3.5 py-2.5 text-[13px]">{message.content || t("assistant.error")}</p>

  const sources = message.sources ?? {}
  const { md, cited } = linkCitations(message.content, sources)
  return (
    <div className="group flex flex-col gap-2">
      <div className="text-[14px] leading-6">
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD} disallowedElements={["img"]} unwrapDisallowed={false}>
          {md}
        </ReactMarkdown>
      </div>
      {!!cited.length && <SourceList refs={cited} sources={sources} />}
      <button
        onClick={() => {
          navigator.clipboard.writeText(message.content).then(() => {
            setCopied(true)
            setTimeout(() => setCopied(false), 1500)
          })
        }}
        className="text-subtle hover:text-foreground flex w-fit items-center gap-1 text-xs opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
      >
        {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
        {copied ? t("assistant.copied") : t("assistant.copy")}
      </button>
    </div>
  )
}

function SourceList({ refs, sources }: { refs: string[]; sources: Record<string, Source> }) {
  const { t } = useI18n()
  return (
    <div className="border-gray-alpha-100 border-t pt-2">
      <p className="text-subtle mb-1 text-xs font-medium">{t("assistant.sources")}</p>
      <ul className="flex flex-wrap gap-1.5">
        {refs.map((r, i) => (
          <li key={r}>
            <Link
              href={`/calls/${sources[r].call_id}`}
              className="hover:bg-gray-alpha-100 inline-flex items-center gap-1.5 rounded-md border border-gray-alpha-200 px-1.5 py-0.5 text-xs"
            >
              <span className="bg-agent-soft text-agent tabular rounded px-1 font-medium">{i + 1}</span>
              <span className="max-w-[180px] truncate">{sources[r].label}</span>
              <span className="text-subtle tabular">{sources[r].date}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** One block per line, each with its own direction, so a Darija line and its English translation both read right. */
function ownLines(children: ReactNode) {
  const lines: ReactNode[][] = [[]]
  Children.toArray(children).forEach((c) => (isValidElement(c) && c.type === "br" ? lines.push([]) : lines.at(-1)!.push(c)))
  if (lines.length === 1) return children
  return lines.map((line, i) => (
    <span key={i} dir="auto" className="block text-start">
      {line}
    </span>
  ))
}

const MD: Components = {
  p: ({ children }) => <p dir="auto" className="mb-3 text-start last:mb-0">{ownLines(children)}</p>,
  ul: ({ children }) => <ul className="mb-3 list-disc ps-5 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="mb-3 list-decimal ps-5 last:mb-0">{children}</ol>,
  li: ({ children }) => <li dir="auto" className="mb-1">{ownLines(children)}</li>,
  h1: ({ children }) => <h3 className="mt-4 mb-2 font-medium first:mt-0">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-4 mb-2 font-medium first:mt-0">{children}</h3>,
  h3: ({ children }) => <h3 className="mt-4 mb-2 font-medium first:mt-0">{children}</h3>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  blockquote: ({ children }) => (
    <blockquote className="border-match my-2 border-s-2 ps-3">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="border-gray-alpha-100 my-4" />,
  code: ({ children }) => <code className="bg-gray-alpha-100 rounded px-1 py-0.5 text-[13px]">{children}</code>,
  table: ({ children }) => (
    <div className="mb-3 overflow-x-auto">
      <table className="w-full text-[13px]">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-gray-alpha-200 border-b px-2 py-1.5 text-start font-medium">{children}</th>,
  td: ({ children }) => <td className="border-gray-alpha-100 tabular border-b px-2 py-1.5">{children}</td>,
  // Answers are built from customer speech, so only our own call citations become links;
  // anything else stays text and no image is ever loaded (see disallowedElements).
  a: ({ href, title, children }) =>
    href?.startsWith("/calls/") ? (
      <Link
        href={href}
        title={title ?? undefined}
        className="bg-agent-soft text-agent hover:bg-agent/20 mx-0.5 inline-grid h-[18px] min-w-[18px] place-items-center rounded px-1 align-[1px] text-[11px] font-medium tabular-nums no-underline"
      >
        {children}
      </Link>
    ) : (
      <span>{children}</span>
    ),
}
