"use client"

import { AlertTriangle, Download, Languages, Loader2, RotateCcw } from "lucide-react"
import Link from "next/link"
import { useParams } from "next/navigation"
import { useEffect, useMemo, useRef, useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import {
  CallStatusPill,
  Meter,
  PageHeader,
  Pill,
  resolutionTone,
  scoreTone,
  SentimentBadge,
  sentimentTone,
  urgencyTone,
  Dot,
} from "@/components/spectral/bits"
import { StackedBar } from "@/components/spectral/charts"
import {
  AudioPlayerButton,
  AudioPlayerDuration,
  AudioPlayerProgress,
  AudioPlayerProvider,
  AudioPlayerSpeed,
  AudioPlayerTime,
  useAudioPlayer,
  useAudioPlayerTime,
} from "@/components/ui/audio-player"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import { Skeleton } from "@/components/ui/skeleton"
import { useI18n } from "@/i18n/provider"
import { fetcher, postJson, type CallDetail, type Segment } from "@/lib/api"
import { clock, isRtl } from "@/lib/format"
import { cn } from "@/lib/utils"

const WORKING = ["queued", "transcribing", "analyzing"]

export default function CallPage() {
  const { id } = useParams<{ id: string }>()
  const { t, ago, duration } = useI18n()
  const { data: call, error, mutate } = useSWR<CallDetail>(`/api/calls/${id}`, fetcher, {
    refreshInterval: (d) => (!d || WORKING.includes(d.status) ? 2000 : 0),
  })
  const { data: audio } = useSWR<{ url: string }>(call ? `/api/calls/${id}/audio` : null, fetcher, {
    revalidateOnFocus: false,
  })
  const [translate, setTranslate] = useState(false)
  const [retrying, setRetrying] = useState(false)
  useBreadcrumbs([
    { label: t("nav.batches"), href: "/batches" },
    ...(call ? [{ label: call.batch.name, href: `/batches/${call.batch.id}` }] : []),
    { label: call?.filename ?? "…" },
  ])

  async function retry() {
    setRetrying(true)
    try {
      await postJson(`/api/calls/${id}/retry`)
      toast.success(t("call.requeued"))
      mutate()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setRetrying(false)
    }
  }

  if (error) return <p className="text-negative text-sm">{error.message}</p>
  if (!call)
    return (
      <div className="mx-auto max-w-[1130px] space-y-4">
        <Skeleton className="h-8 w-80" />
        <Skeleton className="h-20 rounded-2xl" />
        <Skeleton className="h-96 rounded-2xl" />
      </div>
    )

  const working = WORKING.includes(call.status)
  const lowConfidence = call.stt_confidence != null && call.stt_confidence < 0.7

  return (
    <AudioPlayerProvider>
      <div className="mx-auto w-full max-w-[1130px]">
        <PageHeader
          title={
            <span className="flex items-center gap-3">
              <span className="truncate">{call.filename}</span>
              <CallStatusPill status={call.status} />
            </span>
          }
          description={
            <>
              <Link href={`/batches/${call.batch.id}`} className="text-foreground underline underline-offset-2">
                {call.batch.name}
              </Link>
              {` · ${duration(call.duration_sec)} · ${t("call.uploaded", { ago: ago(call.created_at) })}`}
            </>
          }
          actions={
            <>
              {call.segments.some((s) => s.translation_en) && (
                <button
                  onClick={() => setTranslate((t) => !t)}
                  className={cn(outlineBtn, translate && "bg-foreground text-background hover:bg-foreground/85")}
                >
                  <Languages className="size-4" />
                  {t("call.english")}
                </button>
              )}
              {(call.status === "failed" || call.status === "done") && (
                <button onClick={retry} disabled={retrying} className={outlineBtn}>
                  {retrying ? <Loader2 className="size-4 animate-spin" /> : <RotateCcw className="size-4" />}
                  {t("call.rerun")}
                </button>
              )}
              <DropdownMenu>
                <DropdownMenuTrigger className={outlineBtn} disabled={!call.segments.length}>
                  <Download className="size-4" />
                  {t("call.export")}
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  {[
                    ["txt", t("call.exportTxt")],
                    ["srt", t("call.exportSrt")],
                    ["csv", t("call.exportCsv")],
                    ["json", t("call.exportJson")],
                  ].map(([f, l]) => (
                    <DropdownMenuItem key={f} asChild>
                      <a href={`/api/calls/${id}/export?format=${f}`}>{l}</a>
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            </>
          }
        />

        {call.status === "failed" && (
          <div className="bg-negative-soft text-negative mb-6 flex items-start gap-3 rounded-2xl px-4 py-3.5 text-sm">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <div className="flex-1">
              <p className="font-medium">{t("call.couldNotProcess")}</p>
              <p dir="auto" className="mt-0.5 text-start opacity-90">{call.error}</p>
            </div>
            <button onClick={retry} className="underline underline-offset-2">
              {t("call.tryAgain")}
            </button>
          </div>
        )}
        {lowConfidence && call.status === "done" && (
          <div className="bg-warning-soft text-warning mb-6 flex items-center gap-3 rounded-2xl px-4 py-3 text-sm">
            <AlertTriangle className="size-4 shrink-0" />
            {t("call.lowConfidence", { p: Math.round(call.stt_confidence! * 100) })}
          </div>
        )}

        <PlayerBar src={audio?.url} id={call.id} />

        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="min-w-0">
            {working && !call.segments.length ? (
              <div className="bg-surface flex min-h-60 flex-col items-center justify-center gap-2 rounded-2xl">
                <ShimmeringText text={call.status === "analyzing" ? t("call.analysing") : t("call.transcribing")} className="text-sm font-medium" />
                <p className="text-muted-foreground text-xs">{t("call.autoUpdate")}</p>
              </div>
            ) : (
              <Transcript segments={call.segments} translate={translate} />
            )}
          </div>
          <AnalysisPanel call={call} working={working} />
        </div>
      </div>
    </AudioPlayerProvider>
  )
}

const outlineBtn =
  "focus-ring inline-flex h-8 items-center gap-1.5 rounded-[10px] border border-gray-alpha-200 px-2.5 text-[13px] font-medium transition-colors duration-75 hover:bg-gray-alpha-50 disabled:opacity-50"

function PlayerBar({ src, id }: { src?: string; id: string }) {
  const player = useAudioPlayer()
  useEffect(() => {
    if (src) player.setActiveItem({ id, src })
  }, [src, id, player])
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-gray-alpha-200 px-3 py-2.5">
      <AudioPlayerButton variant="default" size="icon" className="size-9 shrink-0 rounded-full" disabled={!src} />
      <AudioPlayerTime className="w-10 text-xs" />
      <AudioPlayerProgress className="flex-1" />
      <AudioPlayerDuration className="w-10 text-end text-xs" />
      <AudioPlayerSpeed variant="ghost" size="icon" className="size-8" />
    </div>
  )
}

function Transcript({ segments, translate }: { segments: Segment[]; translate: boolean }) {
  const { t, tl } = useI18n()
  const player = useAudioPlayer()
  const time = useAudioPlayerTime()
  const listRef = useRef<HTMLOListElement>(null)
  const current = useMemo(
    () => (player.isPlaying || time > 0 ? segments.findIndex((s) => time >= Number(s.start_sec ?? 0) && time < Number(s.end_sec ?? 0)) : -1),
    [segments, time, player.isPlaying],
  )
  useEffect(() => {
    if (current < 0 || !player.isPlaying) return
    listRef.current?.querySelector(`[data-idx="${current}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" })
  }, [current, player.isPlaying])

  if (!segments.length) return <p className="text-muted-foreground text-sm">{t("call.noTranscript")}</p>
  return (
    <ol ref={listRef} className="flex flex-col">
      {segments.map((s, i) => {
        const rtl = isRtl(s.text)
        const agent = s.speaker === "agent"
        return (
          <li
            key={s.id}
            data-idx={i}
            className={cn(
              "group grid grid-cols-[88px_minmax(0,1fr)] gap-4 rounded-xl px-3 py-3 transition-colors",
              i === current ? "bg-gray-alpha-100" : "hover:bg-gray-alpha-50",
            )}
          >
            <div className="pt-0.5">
              <p className={cn("text-xs font-medium", agent ? "text-foreground" : "text-muted-foreground")}>
                {agent ? t("common.agent") : s.speaker === "customer" ? t("common.customer") : t("common.unknown")}
              </p>
              <button
                onClick={() => {
                  player.seek(Number(s.start_sec ?? 0))
                  player.play()
                }}
                className="text-subtle hover:text-foreground tabular mt-0.5 text-xs"
              >
                {clock(s.start_sec)}
              </button>
            </div>
            <div className="min-w-0">
              <p dir="auto" className={cn("text-[15px] leading-7 [unicode-bidi:plaintext]", rtl && "text-[16px]")}>
                {s.text}
              </p>
              {translate && s.translation_en && <p dir="ltr" lang="en" className="text-muted-foreground mt-1 text-start text-sm leading-6">{s.translation_en}</p>}
              <div className="mt-1.5 flex gap-1.5 opacity-70 transition-opacity group-hover:opacity-100">
                {s.language && <Pill>{tl("language", s.language)}</Pill>}
                {s.sentiment && s.sentiment !== "neutral" && (
                  <Pill tone={sentimentTone(s.sentiment)}>
                    <Dot tone={sentimentTone(s.sentiment)} />
                    {tl("enum", s.sentiment)}
                  </Pill>
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1.5 text-sm">
      <span className="text-muted-foreground">{k}</span>
      <span className="text-end">{children}</span>
    </div>
  )
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="border-t border-gray-alpha-100 py-4 first:border-t-0 first:pt-0">
      <p className="text-muted-foreground mb-2 text-xs font-medium">{title}</p>
      {children}
    </div>
  )
}

function AnalysisPanel({ call, working }: { call: CallDetail; working: boolean }) {
  const { t, tl, locale } = useI18n()
  if (working || call.status === "failed" || !call.summary) {
    return (
      <aside className="rounded-2xl border border-gray-alpha-200 p-5">
        <p className="text-sm font-medium">{t("call.analysis")}</p>
        <p className="text-muted-foreground mt-1 text-sm">
          {working ? t("call.availableOnce") : t("call.noAnalysis")}
        </p>
      </aside>
    )
  }
  const a = call.analysis ?? {}
  const ent = a.customer_entities ?? {}
  const mix = Object.entries(call.language_mix ?? {}).map(([key, v]) => ({ key, count: Math.round(Number(v) * 100) }))
  const emotions = Object.entries(call.emotions ?? {}).sort((x, y) => Number(y[1]) - Number(x[1]))

  return (
    <aside className="h-fit rounded-2xl border border-gray-alpha-200 p-5 lg:sticky lg:top-[66px]">
      <Block title={t("call.summary")}>
        <p dir="ltr" lang="en" className="text-start text-sm leading-relaxed">{call.summary}</p>
        {locale !== "en" && <p className="text-subtle mt-1.5 text-xs">{t("call.aiNote")}</p>}
      </Block>

      <Block title={t("call.customerSatisfaction")}>
        <div className="flex items-end justify-between">
          <span className="font-heading tabular text-4xl leading-none tracking-[-0.02em]">{call.satisfaction_score ?? "—"}</span>
          <Pill tone={sentimentTone(call.satisfaction)}>{tl("enum", call.satisfaction)}</Pill>
        </div>
        <Meter value={call.satisfaction_score} tone={scoreTone(call.satisfaction_score)} className="mt-3" />
        <div className="mt-3">
          <Row k={t("call.sentiment")}>
            <SentimentBadge value={call.sentiment} />
          </Row>
          <Row k={t("call.mood")}>{tl("enum", a.sentiment_trajectory)}</Row>
        </div>
      </Block>

      <Block title={t("call.purpose")}>
        <p className="text-sm font-medium">{tl("purpose", call.purpose)}</p>
        <p dir="ltr" lang="en" className="text-muted-foreground mt-1 text-start text-sm leading-relaxed">{call.purpose_detail}</p>
        <div className="mt-3">
          <Row k={t("call.urgency")}>
            <Pill tone={urgencyTone(call.urgency)}>{tl("enum", call.urgency)}</Pill>
          </Row>
          <Row k={t("call.outcome")}>
            <Pill tone={resolutionTone(call.resolution)}>{tl("enum", call.resolution)}</Pill>
          </Row>
        </div>
      </Block>

      {!!a.risk_flags?.length && (
        <Block title={t("call.riskFlags")}>
          <div className="flex flex-wrap gap-1.5">
            {a.risk_flags.map((f) => (
              <Pill key={f} tone="negative">
                {tl("risk", f)}
              </Pill>
            ))}
          </div>
        </Block>
      )}

      {!!call.action_items?.length && (
        <Block title={t("call.followUp")}>
          <ul className="flex flex-col gap-1.5">
            {call.action_items.map((t, i) => (
              <li key={i} dir="ltr" lang="en" className="flex gap-2 text-start text-sm">
                <span className="border-gray-alpha-200 mt-1 size-3.5 shrink-0 rounded border" />
                {t}
              </li>
            ))}
          </ul>
        </Block>
      )}

      <Block title={t("call.emotions")}>
        <ul className="flex flex-col gap-2">
          {emotions.map(([k, v]) => (
            <li key={k} className="grid grid-cols-[84px_1fr_32px] items-center gap-2 text-sm">
              <span className="text-muted-foreground">{tl("enum", k)}</span>
              <Meter value={Number(v) * 100} tone={k === "anger" || k === "frustration" ? "negative" : k === "anxiety" ? "warning" : k === "satisfaction" ? "positive" : "neutral"} />
              <span className="tabular text-end text-xs">{Math.round(Number(v) * 100)}</span>
            </li>
          ))}
        </ul>
      </Block>

      <Block title={t("call.language")}>
        <Row k={t("call.dominant")}>{tl("language", call.dominant_language)}</Row>
        <Row k={t("call.codeSwitching")}>{tl("enum", a.code_switching)}</Row>
        {mix.length > 0 && (
          <div className="mt-2">
            <StackedBar items={mix.filter((m) => m.count > 0)} group="language" />
          </div>
        )}
      </Block>

      {!!call.keywords?.length && (
        <Block title={t("call.keywords")}>
          <div className="flex flex-wrap gap-1.5">
            {call.keywords.map((k) => (
              <Pill key={k}>{k}</Pill>
            ))}
          </div>
        </Block>
      )}

      {(ent.location || ent.reference_number || ent.amount_da || ent.deadline) && (
        <Block title={t("call.extracted")}>
          {ent.location && <Row k={t("call.location")}>{ent.location}</Row>}
          {ent.reference_number && <Row k={t("call.reference")}>{ent.reference_number}</Row>}
          {ent.amount_da != null && <Row k={t("call.amount")}>{Number(ent.amount_da).toLocaleString()} DA</Row>}
          {ent.deadline && <Row k={t("call.deadline")}>{ent.deadline}</Row>}
        </Block>
      )}

      <Block title={t("call.agentPerformance")}>
        <div className="flex items-center gap-3">
          <span className="font-heading tabular text-2xl leading-none">{call.agent_score ?? "—"}</span>
          <Meter value={call.agent_score} tone={scoreTone(call.agent_score)} />
        </div>
        {a.agent_feedback && <p dir="ltr" lang="en" className="text-muted-foreground mt-2 text-start text-sm leading-relaxed">{a.agent_feedback}</p>}
      </Block>

      <Block title={t("call.processing")}>
        <Row k={t("call.speechEngine")}>{call.stt_engine ?? "—"}</Row>
        <Row k={t("call.confidence")}>{call.stt_confidence != null ? `${Math.round(call.stt_confidence * 100)}%` : "—"}</Row>
        <Row k={t("call.analysisModel")}>{call.analysis_model?.replace(/^ag\//, "") ?? "—"}</Row>
        <Row k={t("call.processingTime")}>{call.processing_ms ? `${(call.processing_ms / 1000).toFixed(1)}s` : "—"}</Row>
      </Block>
    </aside>
  )
}
