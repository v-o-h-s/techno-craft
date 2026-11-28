"use client"

import { useEffect, useRef, useState } from "react"
import Link from "next/link"
import { Pencil } from "lucide-react"
import { toast } from "sonner"
import useSWR from "swr"
import { useAudioPlayer, useAudioPlayerTime } from "@/components/ui/audio-player"
import { useI18n } from "@/i18n/provider"
import { fetcher, postJson, type CallDetail, type Finding, type Segment } from "@/lib/api"
import { Highlight } from "@/components/spectral/bits"
import { clock } from "@/lib/format"
import { cn } from "@/lib/utils"

const standardFindings = ["issue", "status", "commitment", "priority", "missing"]
const field = "w-full rounded-lg border border-gray-alpha-200 bg-transparent px-2 py-1.5 text-sm"
const button = "rounded-lg border border-gray-alpha-200 px-3 py-1.5 text-sm hover:bg-gray-alpha-50 disabled:opacity-40"
const empty: Finding = { text: { en: "", fr: "", ar: "" }, segment: null, quote: "" }

export function speakerStyle(speaker: string) {
  if (speaker === "customer") return { text: "text-blue-700 dark:text-blue-300", bar: "bg-blue-500/70", label: "caller" }
  if (speaker === "agent") return { text: "text-emerald-700 dark:text-emerald-300", bar: "bg-emerald-500/70", label: "agent" }
  return { text: "text-foreground", bar: "bg-gray-alpha-300", label: "unknownSpeaker" }
}

export function SpeakerTimeline({ segments, duration }: { segments: Segment[]; duration: number | null }) {
  const { t } = useI18n()
  if (!duration || !segments.some((s) => s.timing !== "estimated" && s.speaker !== "unknown")) return null
  return (
    <div className="relative mt-1 h-1.5 overflow-hidden rounded bg-gray-alpha-100" aria-label={t("review.ranges")}>
      {segments.map((s, index) => {
        const start = s.start_sec
        const end = s.end_sec ?? segments[index + 1]?.start_sec
        if (s.timing === "estimated" || start == null || start >= duration) return null
        const markerEnd = end != null && end > start ? end : start + Math.max(0.25, duration / 200)
        return <span key={s.idx} className={cn("absolute", s.speaker === "unknown" ? "inset-y-0" : s.speaker === "agent" ? "top-0 h-1/2" : "bottom-0 h-1/2", speakerStyle(s.speaker).bar)}
          style={{ left: `${start / duration * 100}%`, width: `${(Math.min(markerEnd, duration) - start) / duration * 100}%` }}
          title={t(`review.${speakerStyle(s.speaker).label}`)} />
      })}
    </div>
  )
}

export function RecordingReview({ call, saved, reviewMode, translated, initialFocus, searchTerm }: { call: CallDetail; saved: () => Promise<unknown>; reviewMode: boolean; translated: boolean; initialFocus: string | null; searchTerm: string | null }) {
  const player = useAudioPlayer()
  const time = useAudioPlayerTime()
  const { locale, t } = useI18n()
  const record = call.analysis?.review
  const current = record?.source === call.processed_at
  const { data: queue } = useSWR<{ id: string; reasons: string[] }[]>(
    reviewMode && current && record?.approved_at ? "/api/calls/review?offset=0" : null,
    fetcher,
    { revalidateOnMount: true },
  )
  const next = queue?.find((item) => item.id !== call.id && item.reasons.length > 0)
  const [edit, setEdit] = useState(false)
  const [busy, setBusy] = useState(false)
  const [line, setLine] = useState<Segment | null>(null)
  const [findings, setFindings] = useState({ ...call.analysis?.findings, ...(current ? record?.findings : {}) })
  const [notes, setNotes] = useState(record?.notes ?? "")
  const [selected, setSelected] = useState<number | null>(initialFocus == null ? null : Number(initialFocus))
  const transcript = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (initialFocus != null && /^\d+$/.test(initialFocus)) {
      transcript.current?.querySelector(`[data-span="${initialFocus}"]`)?.scrollIntoView({ block: "center" })
    }
  }, [initialFocus])
  const keys = [...standardFindings, ...Object.keys(call.analysis?.finding_labels ?? {})]
  const activeRows = call.segments
  const activeFindings = edit ? findings : { ...call.analysis?.findings, ...(current ? record?.findings : {}) }
  const editLabel = t("review.editLine")
  const saveLabel = t("company.save")
  const cancelLabel = t("review.cancel")

  function play(row: Segment) {
    setSelected(row.idx)
    if (row.start_sec == null || row.timing === "estimated") return
    player.seek(Math.max(0, row.start_sec - (call.playback_lead_in ?? 0.4)))
    void player.play()
  }

  async function request(action: "line" | "draft" | "approve" | "refresh") {
    const savingLine = action === "line"
    if (savingLine && !line?.text.trim()) return
    const segments = activeRows.map((row) => savingLine && line?.idx === row.idx ? line : row)
    const pendingFindings = savingLine ? (current ? record?.findings : undefined) : findings
    const checkedFindings = Object.fromEntries(Object.entries(pendingFindings ?? {}).map(([key, item]) => {
      const row = segments.find((segment) => segment.idx === item.segment)
      return [key, row && item.quote && !row.text.includes(item.quote) ? { ...item, segment: null, quote: "" } : item]
    }))
    setBusy(true)
    try {
      await postJson(`/api/calls/${call.id}/review${action === "refresh" ? "/refresh" : ""}`, action === "refresh" ? undefined : {
        revision: record?.revision ?? 0,
        segments: segments.map(({ idx, text, speaker, start_sec }) => ({ idx, text, speaker: speaker === "agent" || speaker === "customer" ? speaker : "unknown", start_sec })),
        findings: checkedFindings,
        notes: savingLine ? record?.notes ?? "" : notes,
        approve: action === "approve",
      })
      await saved()
      setEdit(false)
      if (savingLine) setLine(null)
      toast.success(savingLine ? t("review.lineSaved") : action === "approve" ? t("review.approvedToast") : action === "refresh" ? t("review.refreshed") : t("review.draftSaved"))
    } catch (error) {
      toast.error((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-5 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <section className="min-w-0">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-medium">{t("review.transcript")}</h2>
          {reviewMode ? <button className={button} disabled={!call.segments.length || busy || line != null}
            onClick={() => {
              setFindings(activeFindings)
              setNotes(record?.notes ?? "")
              setEdit(!edit)
            }}>{edit ? t("review.cancel") : t("review.editFindings")}</button>
            : <Link href={`/review/${call.id}`} className={button}>{t("review.open")}</Link>}
        </div>
        <div className="mb-3 flex flex-wrap gap-3 text-xs">
          {["customer", "agent", "unknown"].map((name) => <span key={name} className={speakerStyle(name).text}>{t(`review.${speakerStyle(name).label}`)}</span>)}
        </div>
        {activeRows.some((s) => s.timing === "estimated") && <p className="text-muted-foreground mb-3 text-xs">{t("review.noAnchors")}</p>}
        <div ref={transcript} dir="rtl" className="rounded-xl border border-gray-alpha-200 px-4 py-1 text-right text-[15px] leading-7">
          {activeRows.length ? activeRows.map((row) => {
            const style = speakerStyle(row.speaker)
            const playing = player.isPlaying && row.timing !== "estimated" && row.start_sec != null && row.end_sec != null && time >= row.start_sec && time < row.end_sec
            const text = ((translated && row.translation_en) || row.text).trim()
            const title = `${t(`review.${style.label}`)} · ${row.timing === "estimated" || row.start_sec == null ? t("review.noAnchor") : (row.timing === "chunk" ? t("review.nearby") : t("review.play")) + " " + clock(row.start_sec)}`
            return (
              <div key={row.idx} data-span={row.idx} className="border-b border-dashed border-gray-500/20 py-2.5 last:border-b-0">
                {line?.idx === row.idx ? (
                  <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); void request("line") }}>
                    <textarea autoFocus dir="auto" aria-label={editLabel} className={cn(field, "block min-h-20 text-right")}
                      disabled={busy} value={line.text} onChange={(event) => setLine({ ...line, text: event.target.value })} />
                    <div className="flex flex-wrap gap-2">
                      <select aria-label={t("review.speaker")} className={button} disabled={busy} value={line.speaker} onChange={(event) => setLine({ ...line, speaker: event.target.value })}>
                        <option value="unknown">{t("review.unknownSpeaker")}</option><option value="customer">{t("review.caller")}</option><option value="agent">{t("review.agent")}</option>
                      </select>
                      <button type="button" className={button} disabled={busy} onClick={() => setLine({ ...line, start_sec: Math.round(time * 10) / 10 })}>
                        {t("review.setStart", { time: clock(time) })}
                      </button>
                      <button type="button" className={button} disabled={busy} onClick={() => setLine(null)}>{cancelLabel}</button>
                      <button type="submit" className={cn(button, "bg-foreground text-background hover:bg-foreground/85")} disabled={busy || !line.text.trim()}>{saveLabel}</button>
                    </div>
                  </form>
                ) : (
                  <div className="flex items-start gap-2">
                    <button type="button" dir="auto" onClick={() => play(row)} title={title}
                      className={cn("min-w-0 flex-1 whitespace-pre-wrap break-words rounded text-right hover:bg-gray-alpha-50 focus-visible:bg-gray-alpha-100", style.text,
                        (playing || selected === row.idx) && "bg-gray-alpha-100 underline decoration-dotted underline-offset-4")}>
                      <Highlight text={text} term={searchTerm} />
                    </button>
                    {reviewMode && <button type="button" title={editLabel} aria-label={`${editLabel} ${row.idx + 1}`}
                      className="text-muted-foreground shrink-0 rounded p-1.5 hover:bg-gray-alpha-100 hover:text-foreground disabled:opacity-40"
                      disabled={busy || edit || line != null} onClick={() => setLine(row)}>
                      <Pencil className="size-3.5" />
                    </button>}
                  </div>
                )}
              </div>
            )
          }) : <p className="py-2">{t("review.noTranscript")}</p>}
        </div>
      </section>
      <aside className="space-y-4 rounded-xl border border-gray-alpha-200 p-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-medium">{t("review.findings")}</h2>
          {reviewMode && <button className={button} disabled={busy || edit || line != null || !activeRows.length} onClick={() => request("refresh")}>{t("review.refresh")}</button>}
        </div>
        {current && record?.approved_at && <p className="text-xs text-emerald-700 dark:text-emerald-300">{t("review.approvedBy", { name: record.reviewer ?? "", date: new Date(record.approved_at).toLocaleString(locale) })}</p>}
        {current && record?.findings_stale && <p className="text-warning text-xs">{t("review.staleHelp")}</p>}
        {record && !current && <p className="text-sm">{t("review.reprocessedHelp")}</p>}
        {!!call.analysis?.classifications?.length && <dl className="space-y-2 border-t border-gray-alpha-100 pt-3 text-sm">
          {call.analysis.classifications.map((entry) => <div key={entry.key} className="flex justify-between gap-3">
            <dt dir="auto" className="font-medium">{entry.label}</dt>
            <dd dir="auto" className="text-muted-foreground">{entry.value ?? t("review.unclassified")}</dd>
          </div>)}
        </dl>}
        {keys.map((key) => {
          const label = call.analysis?.finding_labels?.[key] ?? t(`review.${key}`)
          const item = activeFindings[key] ?? empty
          const linked = activeRows.find((row) => row.idx === item.segment && item.quote && row.text.includes(item.quote))
          const change = (value: Partial<Finding>) => setFindings((old) => ({ ...old, [key]: { ...(old[key] ?? empty), ...value } }))
          return <div key={key} className="space-y-1.5 border-t border-gray-alpha-100 pt-3">
            <h3 className="text-sm font-medium">{label}</h3>
            {edit ? <>
              <textarea dir="auto" aria-label={label} className={field} value={item.text[locale]} onChange={(event) => change({ text: { ...item.text, [locale]: event.target.value } })} />
              <select aria-label={t("review.evidence")} className={field} value={item.segment ?? ""} onChange={(event) => {
                const row = activeRows.find((entry) => String(entry.idx) === event.target.value)
                change({ segment: row?.idx ?? null, quote: row?.text.slice(0, 2000) ?? "" })
              }}><option value="">{t("review.noQuote")}</option>{activeRows.map((row) => <option key={row.idx} value={row.idx}>{row.idx + 1}. {row.text.slice(0, 80)}</option>)}</select>
              {item.segment != null && <textarea dir="auto" aria-label={t("review.exactQuote")} className={field} value={item.quote} onChange={(event) => change({ quote: event.target.value })} />}
            </> : <p dir="auto" className="text-sm leading-relaxed">{item.text[locale] || item.text.en || t("review.needsReview")}</p>}
            {!edit && !linked && (item.text[locale] || item.text.en) && <p className="text-warning text-xs">{t("review.verifyQuote")}</p>}
            {linked && <button type="button" dir="auto" onClick={() => play(linked)} className={cn(button, "block max-w-full whitespace-normal text-start")}>“{item.redacted_quote ?? item.quote}”</button>}
          </div>
        })}
        {edit && <>
          <textarea aria-label={t("review.notes")} placeholder={t("review.notes")} className={field} value={notes} onChange={(event) => setNotes(event.target.value)} />
          <div className="flex gap-2">
            <button className={button} disabled={busy} onClick={() => request("draft")}>{t("review.saveDraft")}</button>
            <button className={cn(button, "bg-foreground text-background hover:bg-foreground/85")} disabled={busy} onClick={() => request("approve")}>{t("review.approve")}</button>
          </div>
        </>}
        {!edit && current && record?.notes && <p dir="auto" className="text-sm">{record.notes}</p>}
        {next && <Link className={cn(button, "inline-flex")} href={`/review/${next.id}`}>{t("review.nextRecording")}</Link>}
        {reviewMode && <Link className="block text-sm underline" href="/review">{t("review.back")}</Link>}
      </aside>
    </div>
  )
}
