"use client"

import { AlertTriangle, Download, Languages, Loader2, MessagesSquare, RotateCcw, Trash2 } from "lucide-react"
import dynamic from "next/dynamic"
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation"
import { useEffect, useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { CallStatusPill, PageHeader } from "@/components/spectral/bits"
import { RecordingReview, SpeakerTimeline } from "@/components/spectral/recording-review"
import {
  AudioPlayerButton,
  AudioPlayerDuration,
  AudioPlayerProgress,
  AudioPlayerProvider,
  AudioPlayerSpeed,
  AudioPlayerTime,
  useAudioPlayer,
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
import { useI18n } from "@/i18n/provider"
import { api, fetcher, postJson, type CallDetail, type Segment } from "@/lib/api"
import { cn } from "@/lib/utils"

const WORKING = ["queued", "transcribing", "analyzing"]

// Reads the saved conversation from localStorage, so it renders in the browser only.
const AssistantChat = dynamic(() => import("@/components/spectral/assistant-chat").then((m) => m.AssistantChat), { ssr: false })

export default function CallPage() {
  const { id } = useParams<{ id: string }>()
  const router = useRouter()
  const reviewMode = usePathname().startsWith("/review/")
  const { t, ago, duration } = useI18n()
  const { data: call, error, mutate } = useSWR<CallDetail>(`/api/calls/${id}`, fetcher, {
    refreshInterval: (d) => (!d || WORKING.includes(d.status) ? 2000 : 0),
  })
  const { data: audio } = useSWR<{ url: string }>(call ? `/api/calls/${id}/audio` : null, fetcher, {
    revalidateOnFocus: false,
  })
  const params = useSearchParams()
  const [retrying, setRetrying] = useState(false)
  const [askOpen, setAskOpen] = useState(false)
  const [translate, setTranslate] = useState(false)
  useBreadcrumbs([
    { label: t(reviewMode ? "nav.review" : "nav.calls"), href: reviewMode ? "/review" : "/calls" },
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
              {call.segments.length > 0 && (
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
              {!reviewMode && (call.status === "failed" || call.status === "done") && (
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

        <div className="bg-background sticky top-0 z-10 pb-2">
          <PlayerBar src={audio?.url} id={call.id} />
          <SpeakerTimeline segments={call.segments} duration={call.duration_sec} />
        </div>
        {working && !call.segments.length ? (
          <div className="bg-surface flex min-h-60 flex-col items-center justify-center gap-2 rounded-2xl">
            <ShimmeringText text={call.status === "analyzing" ? t("call.analysing") : t("call.transcribing")} className="text-sm font-medium" />
            <p className="text-muted-foreground text-xs">{t("call.autoUpdate")}</p>
          </div>
        ) : (
          <RecordingReview key={call.id} call={call} saved={mutate} reviewMode={reviewMode && !working}
            translated={translate} initialFocus={params.get("seg")} searchTerm={params.get("q")} />
        )}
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
