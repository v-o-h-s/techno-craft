"use client"

import { RotateCcw } from "lucide-react"
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"

import { useI18n } from "@/i18n/provider"
import { cn } from "@/lib/utils"

/**
 * The hero: one call being understood. A playhead runs across the recording, which is
 * already cut at its silences; each chunk's words appear as it finishes, then the
 * ticket fills in. Plays once on load; reduced-motion users get the finished state.
 */

const BARS = 112
// Speech chunks as [firstBar, lastBar]; the bars between them are pauses.
const CHUNKS: [number, number][] = [[2, 22], [27, 55], [60, 83], [88, 109]]
// dir is set per line: the browser would guess from the first word, which misplaces punctuation in mixed lines.
const LINES = [
  { speaker: "agent", dir: "ltr", text: "Service client, bonjour. واش نقدر نعاونك؟" },
  { speaker: "customer", dir: "rtl", text: "السلام عليكم، la facture تاع الغاز جاتني غالية بزاف هاد le trimestre." },
  { speaker: "agent", dir: "rtl", text: "عطيني le numéro تاع العقد ونشوفلك." },
  { speaker: "customer", dir: "rtl", text: "العقد 0412 7789. خلصت en ligne و مازال يبان impayé." },
] as const
const DURATION_MS = 9000

function amplitude(i: number) {
  const inChunk = CHUNKS.some(([a, b]) => i >= a && i <= b)
  if (!inChunk) return 0.06 + 0.03 * Math.abs(Math.sin(i * 1.7))
  const v = 0.35 + 0.3 * Math.abs(Math.sin(i * 0.9)) + 0.25 * Math.abs(Math.sin(i * 2.3 + 1)) + 0.1 * Math.abs(Math.cos(i * 5.1))
  return Math.min(1, v)
}
const HEIGHTS = Array.from({ length: BARS }, (_, i) => amplitude(i))

const REDUCED = "(prefers-reduced-motion: reduce)"

function useReducedMotion() {
  return useSyncExternalStore(
    (on) => {
      const m = window.matchMedia(REDUCED)
      m.addEventListener("change", on)
      return () => m.removeEventListener("change", on)
    },
    () => window.matchMedia(REDUCED).matches,
    () => false,
  )
}

export function HeroDemo() {
  const { t } = useI18n()
  const reduced = useReducedMotion()
  const [played, setProgress] = useState(0) // 0 → 1 across the recording
  const frame = useRef<number | null>(null)

  const play = useCallback(() => {
    if (frame.current) cancelAnimationFrame(frame.current)
    const start = performance.now()
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / DURATION_MS)
      setProgress(p)
      if (p < 1) frame.current = requestAnimationFrame(tick)
    }
    frame.current = requestAnimationFrame(tick)
  }, [])

  useEffect(() => {
    if (reduced) return
    const id = window.setTimeout(play, 600)
    return () => {
      window.clearTimeout(id)
      if (frame.current) cancelAnimationFrame(frame.current)
    }
  }, [reduced, play])

  const progress = reduced ? 1 : played
  const head = progress * BARS
  const chunkDone = CHUNKS.map(([, b]) => head > b + 1)
  const chunkActive = CHUNKS.map(([a, b]) => head >= a && head <= b + 1)
  const done = progress >= 1
  const fields = done ? 4 : chunkDone.filter(Boolean).length // ticket fills as the call goes on

  return (
    <figure className="relative overflow-hidden rounded-[28px] border border-gray-alpha-200 bg-surface">
      <figcaption className="sr-only">{t("marketing.hero.demoLabel")}</figcaption>
      <div className="grid lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
        {/* recording + transcript */}
        <div className="p-5 sm:p-7">
          <div className="relative" aria-hidden>
            <div className="flex h-20 items-center gap-px sm:gap-[3px]">
              {HEIGHTS.map((h, i) => (
                <span
                  key={i}
                  className={cn(
                    "flex-1 rounded-full transition-colors duration-150",
                    i < head ? "bg-foreground" : "bg-gray-alpha-200",
                  )}
                  style={{ height: `${Math.max(6, h * 100)}%` }}
                />
              ))}
            </div>
            {/* chunk brackets: where the call was cut */}
            <div className="relative mt-3 h-6">
              {CHUNKS.map(([a, b], i) => (
                <div
                  key={i}
                  className={cn(
                    "absolute top-0 h-6 border-x border-b px-1.5 pt-0.5 text-[11px] leading-none transition-colors duration-300",
                    "rounded-b-md",
                    chunkDone[i] ? "border-foreground/40 text-foreground" : chunkActive[i] ? "border-foreground/25 text-muted-foreground" : "border-gray-alpha-200 text-subtle",
                  )}
                  style={{ insetInlineStart: `${(a / BARS) * 100}%`, width: `${((b - a + 1) / BARS) * 100}%` }}
                >
                  <span className="relative top-2">{t("marketing.hero.chunk", { n: i + 1 })}</span>
                </div>
              ))}
            </div>
          </div>

          <ol className="mt-6 space-y-3" aria-live="off">
            {LINES.map((line, i) => (
              <li
                key={i}
                className={cn(
                  "grid grid-cols-[72px_minmax(0,1fr)] gap-3 transition-all duration-500",
                  chunkDone[i] ? "opacity-100" : chunkActive[i] ? "opacity-60" : "opacity-0",
                )}
              >
                <span className="pt-0.5 text-[12px] text-muted-foreground">
                  {line.speaker === "agent" ? t("marketing.hero.agent") : t("marketing.hero.customer")}
                </span>
                {chunkDone[i] || reduced ? (
                  <p dir={line.dir} className="text-[15px] leading-relaxed text-start">{line.text}</p>
                ) : (
                  <p className="text-[14px] text-subtle">{chunkActive[i] ? t("marketing.hero.listening") : " "}</p>
                )}
              </li>
            ))}
          </ol>
        </div>

        {/* the ticket it becomes */}
        <div className="border-t border-gray-alpha-200 bg-background p-5 sm:p-7 lg:border-t-0 lg:border-s">
          <div className="mb-5 flex items-center justify-between">
            <h3 className="text-[15px] font-medium">{t("marketing.hero.ticket")}</h3>
            {done && !reduced && (
              <button
                type="button"
                onClick={play}
                className="focus-ring inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-[13px] text-muted-foreground hover:text-foreground"
              >
                <RotateCcw className="size-3.5" />
                {t("marketing.hero.replay")}
              </button>
            )}
          </div>
          <dl className="space-y-4">
            <TicketField show={fields >= 1} label={t("marketing.hero.intent")}>
              {t("marketing.hero.intentValue")}
            </TicketField>
            <TicketField show={fields >= 2} label={t("marketing.hero.sentiment")}>
              <span className="inline-flex items-center gap-2">
                <SentimentLine />
                {t("marketing.hero.sentimentValue")}
              </span>
            </TicketField>
            <TicketField show={fields >= 3} label={t("marketing.hero.contract")}>
              <span className="font-mono text-[14px]" dir="ltr">0412 7789</span>
            </TicketField>
            <TicketField show={fields >= 4} label={t("marketing.hero.nextStep")}>
              {t("marketing.hero.nextStepValue")}
            </TicketField>
            <TicketField show={done} label={t("marketing.hero.summary")}>
              <span className="text-muted-foreground">{t("marketing.hero.summaryValue")}</span>
            </TicketField>
          </dl>
        </div>
      </div>
    </figure>
  )
}

function TicketField({ show, label, children }: { show: boolean; label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[96px_minmax(0,1fr)] gap-3">
      <dt className="pt-px text-[13px] text-muted-foreground">{label}</dt>
      <dd className="relative min-h-5 text-[14px]">
        <span className={cn("block transition-all duration-500", show ? "opacity-100" : "translate-y-1 opacity-0")}>{children}</span>
        <span
          aria-hidden
          className={cn("absolute inset-y-1 start-0 w-3/4 rounded bg-gray-alpha-100 transition-opacity duration-300", show ? "opacity-0" : "opacity-100")}
        />
      </dd>
    </div>
  )
}

/** Sentiment across the call: starts low, ends near neutral. The only colour in the hero. */
function SentimentLine() {
  return (
    <svg viewBox="0 0 48 16" className="h-4 w-12 shrink-0" aria-hidden>
      <path d="M1 13 L12 12 L22 10 L32 7 L47 5" fill="none" stroke="var(--positive)" strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="1.5" cy="13" r="1.6" fill="var(--negative)" />
    </svg>
  )
}
