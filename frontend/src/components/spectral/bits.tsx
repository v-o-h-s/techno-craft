"use client"

import { Loader2 } from "lucide-react"

import { useI18n } from "@/i18n/provider"
import type { CallStatus, Sentiment } from "@/lib/api"
import { cn } from "@/lib/utils"

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: React.ReactNode
  description?: React.ReactNode
  actions?: React.ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="font-heading text-2xl leading-none tracking-[-0.01em]">{title}</h1>
        {description && <p className="text-muted-foreground mt-2 text-sm">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

type Tone = "neutral" | "positive" | "warning" | "negative" | "solid"

const TONES: Record<Tone, string> = {
  neutral: "bg-gray-alpha-100 text-foreground/80",
  positive: "bg-positive-soft text-positive",
  warning: "bg-warning-soft text-warning",
  negative: "bg-negative-soft text-negative",
  solid: "bg-foreground text-background",
}

export function Pill({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex h-[22px] items-center gap-1 rounded-md px-1.5 text-xs font-medium whitespace-nowrap",
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function Dot({ tone }: { tone: Tone }) {
  const c = { neutral: "bg-subtle", positive: "bg-positive", warning: "bg-warning", negative: "bg-negative", solid: "bg-foreground" }[tone]
  return <span className={cn("size-1.5 shrink-0 rounded-full", c)} />
}

export const sentimentTone = (s: string | null | undefined): Tone =>
  s === "positive" || s === "satisfied" ? "positive" : s === "negative" || s === "unsatisfied" ? "negative" : "neutral"

export const intentTone = (i: string | null | undefined): Tone =>
  i === "emergency" ? "negative" : i === "complaint" || i === "incident_report" ? "warning" : "neutral"


export function SentimentBadge({ value }: { value: Sentiment | string | null | undefined }) {
  const { tl } = useI18n()
  if (!value) return <span className="text-subtle">—</span>
  return (
    <Pill tone={sentimentTone(value)}>
      <Dot tone={sentimentTone(value)} />
      {tl("enum", value)}
    </Pill>
  )
}

const WORKING: CallStatus[] = ["queued", "transcribing", "analyzing"]

export function CallStatusPill({ status }: { status: CallStatus }) {
  const { t } = useI18n()
  if (WORKING.includes(status))
    return (
      <Pill>
        <Loader2 className="size-3 animate-spin" />
        {t(`status.${status}`)}
      </Pill>
    )
  return status === "done" ? <Pill tone="positive">{t("status.done")}</Pill> : <Pill tone="negative">{t("status.failed")}</Pill>
}

export function StatCard({
  label: title,
  value,
  hint,
  tone,
}: {
  label: string
  value: React.ReactNode
  hint?: React.ReactNode
  tone?: Tone
}) {
  return (
    <div className="rounded-2xl border border-gray-alpha-200 p-4">
      <p className="text-muted-foreground text-[13px] font-medium">{title}</p>
      <p
        className={cn(
          "font-heading tabular mt-2 text-[26px] leading-none tracking-[-0.02em]",
          tone === "positive" && "text-positive",
          tone === "negative" && "text-negative",
          tone === "warning" && "text-warning",
        )}
      >
        {value}
      </p>
      {hint && <p className="text-muted-foreground mt-2 text-xs">{hint}</p>}
    </div>
  )
}

/** Marks every case-insensitive occurrence of `term` in `text`. */
export function Highlight({ text, term }: { text: string; term?: string | null }) {
  const q = term?.trim()
  if (!q) return <>{text}</>
  const parts = text.split(new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"))
  return (
    <>
      {parts.map((p, i) =>
        i % 2 ? (
          <mark key={i} className="bg-match text-foreground rounded-[3px] px-0.5 font-medium">
            {p}
          </mark>
        ) : (
          p
        ),
      )}
    </>
  )
}

/** Agent / customer label, coloured so the two sides of a call are easy to tell apart. */
export function SpeakerTag({ speaker, className }: { speaker: string; className?: string }) {
  const { t } = useI18n()
  return (
    <span
      className={cn(
        "inline-flex w-fit items-center rounded-md px-1.5 py-px text-[11px] font-medium",
        speaker === "agent" ? "bg-agent-soft text-agent" : speaker === "customer" ? "bg-customer-soft text-customer" : "bg-gray-alpha-100 text-muted-foreground",
        className,
      )}
    >
      {speaker === "agent" ? t("common.agent") : speaker === "customer" ? t("common.customer") : t("common.unknown")}
    </span>
  )
}

export function Section({
  title,
  description,
  actions,
  className,
  children,
}: {
  title: React.ReactNode
  description?: React.ReactNode
  actions?: React.ReactNode
  className?: string
  children: React.ReactNode
}) {
  return (
    <section className={cn("rounded-2xl border border-gray-alpha-200 p-5", className)}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-medium">{title}</h2>
          {description && <p className="text-muted-foreground mt-0.5 text-xs">{description}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  )
}

/** Thin horizontal meter, 0..max. */
export function Meter({ value, max = 100, tone = "solid", className }: { value: number | null | undefined; max?: number; tone?: Tone; className?: string }) {
  const w = value == null ? 0 : Math.max(0, Math.min(100, (Number(value) / max) * 100))
  const bar = { neutral: "bg-subtle", positive: "bg-positive", warning: "bg-warning", negative: "bg-negative", solid: "bg-foreground" }[tone]
  return (
    <div className={cn("bg-gray-alpha-100 h-1.5 w-full overflow-hidden rounded-full", className)}>
      <div className={cn("h-full rounded-full transition-[width] duration-500", bar)} style={{ width: `${w}%` }} />
    </div>
  )
}

export function EmptyState({ icon, title, children }: { icon?: React.ReactNode; title: string; children?: React.ReactNode }) {
  return (
    <div className="bg-surface flex flex-col items-center justify-center rounded-2xl px-6 py-14 text-center">
      {icon && <div className="text-muted-foreground mb-3">{icon}</div>}
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="text-muted-foreground mt-1 max-w-sm text-sm">{children}</div>}
    </div>
  )
}

export function scoreTone(v: number | null | undefined): Tone {
  if (v == null) return "neutral"
  return v >= 70 ? "positive" : v >= 45 ? "warning" : "negative"
}
