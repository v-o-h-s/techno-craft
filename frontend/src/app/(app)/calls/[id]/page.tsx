"use client"

import { AlertTriangle, Download, Languages, Loader2, MessagesSquare, RotateCcw, Trash2 } from "lucide-react"
import dynamic from "next/dynamic"
import { useParams, useRouter, useSearchParams } from "next/navigation"
import { useEffect, useMemo, useRef, useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import {
  CallStatusPill,
  Highlight,
  PageHeader,
  Pill,
  SentimentBadge,
  SpeakerTag,
  intentTone,
} from "@/components/spectral/bits"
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
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import { Skeleton } from "@/components/ui/skeleton"
import { usePurposeLabel } from "@/lib/company"
import { useI18n } from "@/i18n/provider"
import { api, fetcher, postJson, type CallDetail, type Segment } from "@/lib/api"
import { clock, isRtl } from "@/lib/format"
import { cn } from "@/lib/utils"

const WORKING = ["queued", "transcribing", "analyzing"]

// Reads the saved conversation from localStorage, so it renders in the browser only.
const AssistantChat = dynamic(() => import("@/components/spectral/assistant-chat").then((m) => m.AssistantChat), { ssr: false })

export default function CallPage() {
  const { id } = useParams<{ id: string }>()
  const router = useRouter()
  const { t, ago, duration } = useI18n()
  const { data: call, error, mutate } = useSWR<CallDetail>(`/api/calls/${id}`, fetcher, {
    refreshInterval: (d) => (!d || WORKING.includes(d.status) ? 2000 : 0),
  })
  const { data: audio } = useSWR<{ url: string }>(call ? `/api/calls/${id}/audio` : null, fetcher, {
    revalidateOnFocus: false,
  })
  // Opened from a search result: ?seg= is the matching line, ?q= the searched words.
  const params = useSearchParams()
  const term = params.get("q")
  const focus = params.get("seg") != null ? Number(params.get("seg")) : null
  const [translateChoice, setTranslate] = useState<boolean | null>(null)
  const [retrying, setRetrying] = useState(false)
  const [askOpen, setAskOpen] = useState(false)
  const focusSeg = focus != null ? call?.segments.find((s) => s.idx === focus) : undefined
  const matchInTranslation = !!term && !!focusSeg && !focusSeg.text.toLowerCase().includes(term.toLowerCase()) && !!focusSeg.translation_en
  // Until toggled, translations show when the searched words only appear in English.
  const translate = translateChoice ?? matchInTranslation
  useBreadcrumbs([
    { label: t("nav.calls"), href: "/calls" },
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

  async function remove() {
    if (!call || !confirm(t("callsPage.confirmDelete", { name: call.filename }))) return
    try {
      await api(`/api/calls/${id}`, { method: "DELETE" })
      toast.success(t("callsPage.deleted"))
      router.replace("/calls")
    } catch (e) {
      toast.error((e as Error).message)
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
              <span dir="auto" className="truncate">{call.filename}</span>
              <CallStatusPill status={call.status} />
            </span>
          }
          description={`${duration(call.duration_sec)} · ${t("call.uploaded", { ago: ago(call.created_at) })}`}
          actions={
            <>
              {call.status === "done" && (
                <button onClick={() => setAskOpen(true)} className={outlineBtn}>
                  <MessagesSquare className="size-4" />
                  {t("assistant.askAi")}
                </button>
              )}
              {call.segments.some((s) => s.translation_en) && (
                <button
                  onClick={() => setTranslate(!translate)}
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
              <button onClick={remove} aria-label={t("callsPage.delete")} className={cn(outlineBtn, "w-8 justify-center px-0")}>
                <Trash2 className="size-4" />
              </button>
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
              <Transcript segments={call.segments} translate={translate} focus={focus} term={term} />
            )}
          </div>
          <AnalysisPanel call={call} working={working} />
        </div>
      </div>
      <Sheet open={askOpen} onOpenChange={setAskOpen}>
        <SheetContent className="w-full gap-0 p-5 sm:max-w-[520px]">
          <SheetHeader className="p-0 pb-3">
            <SheetTitle>{t("assistant.callEmptyTitle")}</SheetTitle>
            <SheetDescription dir="auto" className="truncate">{call.filename}</SheetDescription>
          </SheetHeader>
          <AssistantChat
            storageKey={`spectral.assistant.call.${id}`}
            callId={id}
            className="flex-1"
            emptyTitle={t("assistant.callEmptyTitle")}
            placeholder={t("assistant.callPlaceholder")}
            suggestions={["c1", "c2", "c3", "c4"].map((k) => t(`assistant.${k}`))}
          />
        </SheetContent>
      </Sheet>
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

function Transcript({ segments, translate, focus, term }: { segments: Segment[]; translate: boolean; focus: number | null; term: string | null }) {
  const { t } = useI18n()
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
  useEffect(() => {
    if (focus == null) return
    listRef.current?.querySelector(`[data-seg="${focus}"]`)?.scrollIntoView({ block: "center" })
  }, [focus, segments.length])

  if (!segments.length) return <p className="text-muted-foreground text-sm">{t("call.noTranscript")}</p>
  return (
    <ol ref={listRef} className="flex flex-col">
      {segments.map((s, i) => {
        const rtl = isRtl(s.text)
        return (
          <li
            key={s.id}
            data-idx={i}
            data-seg={s.idx}
            className={cn(
              "group grid grid-cols-[88px_minmax(0,1fr)] gap-4 rounded-xl px-3 py-3 transition-colors",
              i === current ? "bg-gray-alpha-100" : s.idx === focus ? "bg-warning-soft/50" : "hover:bg-gray-alpha-50",
            )}
          >
            <div className="pt-0.5">
              <SpeakerTag speaker={s.speaker} />
              <button
                onClick={() => {
                  player.seek(Number(s.start_sec ?? 0))
                  player.play()
                }}
                className="text-subtle hover:text-foreground tabular mt-1 block text-xs"
              >
                {clock(s.start_sec)}
              </button>
            </div>
            <div className="min-w-0">
              <p dir="auto" className={cn("text-[15px] leading-7 [unicode-bidi:plaintext]", rtl && "text-[16px]")}>
                <Highlight text={s.text} term={term} />
              </p>
              {translate && s.translation_en && (
                <p dir="ltr" lang="en" className="text-muted-foreground mt-1 text-start text-sm leading-6">
                  <Highlight text={s.translation_en} term={term} />
                </p>
              )}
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
  const purposeLabel = usePurposeLabel()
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
  const localized = a.localized?.[locale]
  const analysisLang = localized ? locale : "en"
  const actionItems = localized?.action_items ?? call.action_items
  const ent = a.customer_entities ?? {}

  return (
    <aside className="h-fit rounded-2xl border border-gray-alpha-200 p-5 lg:sticky lg:top-[66px]">
      <Block title={t("call.summary")}>
        <p dir="auto" lang={analysisLang} className="text-start text-sm leading-relaxed">{localized?.summary ?? call.summary}</p>
        {locale !== "en" && !localized && <p className="text-subtle mt-1.5 text-xs">{t("call.aiNote")}</p>}
      </Block>

      <Block title={t("call.sentiment")}>
        <div className="flex items-center justify-between">
          <SentimentBadge value={call.sentiment} />
          {call.sentiment_score != null && (
            <span dir="ltr" className="tabular text-muted-foreground text-sm">
              {(call.sentiment_score > 0 ? "+" : "") + Number(call.sentiment_score).toFixed(2)}
            </span>
          )}
        </div>
        <div className="mt-3">
          <Row k={t("call.mood")}>{tl("enum", a.sentiment_trajectory)}</Row>
        </div>
      </Block>

      <Block title={t("call.purpose")}>
        <p className="text-sm font-medium">{purposeLabel(call.purpose)}</p>
        <p dir="auto" lang={analysisLang} className="text-muted-foreground mt-1 text-start text-sm leading-relaxed">{localized?.purpose_detail ?? call.purpose_detail}</p>
        <div className="mt-3">
          <Row k={t("call.intent")}>
            {call.intent ? <Pill tone={intentTone(call.intent)}>{tl("intent", call.intent)}</Pill> : "—"}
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

      {!!actionItems?.length && (
        <Block title={t("call.followUp")}>
          <ul className="flex flex-col gap-1.5">
            {actionItems.map((item, i) => (
              <li key={i} dir="auto" lang={analysisLang} className="flex gap-2 text-start text-sm">
                <span className="border-gray-alpha-200 mt-1 size-3.5 shrink-0 rounded border" />
                {item}
              </li>
            ))}
          </ul>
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

    </aside>
  )
}
