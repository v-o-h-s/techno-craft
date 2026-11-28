"use client"

import { ArrowUp, FileAudio, FolderOpen, Languages, Mic, Square, Upload, X } from "lucide-react"
import { useRouter } from "next/navigation"
import { useCallback, useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { useSWRConfig } from "swr"

import { AudioPlayerButton, AudioPlayerProvider } from "@/components/ui/audio-player"
import { LiveWaveform } from "@/components/ui/live-waveform"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { isCallsKey } from "@/components/spectral/calls-table"
import { useI18n } from "@/i18n/provider"
import { uploadCalls } from "@/lib/api"
import { bytes, clock } from "@/lib/format"
import { cn } from "@/lib/utils"

const ACCEPT = [".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm", ".amr", ".3gp", ".wma", ".mp4"]
const MAX_MB = 100

type Staged = { id: string; file: File; url: string; duration: number | null; error: string | null }

type T = (path: string, vars?: Record<string, string | number>) => string

function validate(file: File, t: T): string | null {
  const ext = "." + (file.name.split(".").pop() ?? "").toLowerCase()
  if (!ACCEPT.includes(ext)) return t("upload.errUnsupported", { ext })
  if (file.size === 0) return t("upload.errEmpty")
  if (file.size > MAX_MB * 1024 * 1024) return t("upload.errTooLarge", { mb: MAX_MB })
  return null
}

export function UploadCard() {
  const { t, duration: fmtDuration } = useI18n()
  const router = useRouter()
  const { mutate } = useSWRConfig()
  const inputRef = useRef<HTMLInputElement>(null)
  const folderRef = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<Staged[]>([])
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [recordingStream, setRecordingStream] = useState<MediaStream | null>(null)
  const recording = recordingStream !== null
  const [recSeconds, setRecSeconds] = useState(0)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const startingRef = useRef(false)
  const mountedRef = useRef(false)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      const recorder = recorderRef.current
      if (!recorder) return
      recorderRef.current = null
      if (recorder.state !== "inactive") recorder.stop()
      recorder.stream.getTracks().forEach((track) => track.stop())
    }
  }, [])

  const add = useCallback((list: FileList | File[], recordedDuration?: number) => {
    const next: Staged[] = Array.from(list)
      .filter((f) => !f.name.startsWith("."))
      .map((file) => ({
        id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        url: URL.createObjectURL(file),
        duration: recordedDuration ?? null,
        error: validate(file, t),
      }))
    setFiles((prev) => [...prev, ...next])
    // Read durations from metadata; a file the browser can't decode is flagged.
    next.forEach((s) => {
      if (s.error) return
      const a = new Audio()
      a.preload = "metadata"
      a.onloadedmetadata = () => {
        if (Number.isFinite(a.duration)) {
          setFiles((prev) => prev.map((p) => p.id === s.id ? { ...p, duration: a.duration } : p))
        }
      }
      a.onerror = () =>
        setFiles((prev) =>
          prev.map((p) => (p.id === s.id && /\.(mp3|wav|ogg|m4a|flac)$/i.test(p.file.name) ? { ...p, error: t("upload.errDecode") } : p)),
        )
      a.src = s.url
    })
  }, [t])

  const remove = (id: string) =>
    setFiles((prev) => {
      const f = prev.find((p) => p.id === id)
      if (f) URL.revokeObjectURL(f.url)
      return prev.filter((p) => p.id !== id)
    })

  useEffect(() => {
    if (!recording) return
    const t = setInterval(() => setRecSeconds((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [recording])

  async function startRecording() {
    if (startingRef.current || recorderRef.current) return
    startingRef.current = true
    let stream: MediaStream | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      })
      if (!mountedRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      const formats = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"]
      const mimeType = formats.find((format) => MediaRecorder.isTypeSupported(format))
      const rec = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 128000 })
      const chunks: Blob[] = []
      const startedAt = performance.now()
      rec.ondataavailable = ({ data }) => {
        if (data.size) chunks.push(data)
      }
      rec.onstop = () => {
        rec.stream.getTracks().forEach((track) => track.stop())
        if (!mountedRef.current || recorderRef.current !== rec) return
        recorderRef.current = null
        setRecordingStream(null)
        const type = rec.mimeType || chunks[0]?.type || "audio/webm"
        const container = type.split(";")[0]
        const extension = container === "audio/mp4" ? "m4a" : container === "audio/ogg" ? "ogg" : "webm"
        const stamp = new Date().toISOString().slice(0, 19).replace(/[T:]/g, "-")
        add([new File(chunks, `recording-${stamp}.${extension}`, { type })], (performance.now() - startedAt) / 1000)
      }
      rec.start()
      recorderRef.current = rec
      setRecSeconds(0)
      setRecordingStream(stream)
    } catch {
      stream?.getTracks().forEach((track) => track.stop())
      if (mountedRef.current) toast.error(t("upload.micDenied"))
    } finally {
      startingRef.current = false
    }
  }

  function stopRecording() {
    const recorder = recorderRef.current
    if (recorder && recorder.state !== "inactive") recorder.stop()
  }

  const valid = files.filter((f) => !f.error)
  const totalSize = valid.reduce((s, f) => s + f.file.size, 0)
  const totalDur = valid.reduce((s, f) => s + (f.duration ?? 0), 0)
  const busy = progress !== null

  async function submit() {
    if (!valid.length || busy) return
    setProgress(0)
    try {
      const res = await uploadCalls(
        valid.map((f) => f.file),
        setProgress,
      )
      res.rejected.forEach((r) => toast.error(`${r.filename}: ${r.error}`))
      files.forEach((f) => URL.revokeObjectURL(f.url))
      if (res.call_ids.length === 1) {
        router.push(`/calls/${res.call_ids[0]}`)
        return
      }
      // Several recordings: stay here and watch them fill in the recent calls list.
      toast.success(t("upload.queuedMany", { n: res.accepted }))
      setFiles([])
      setProgress(null)
      mutate(isCallsKey)
    } catch (e) {
      const err = e as Error & { detail?: { rejected?: { filename: string; error: string }[] } }
      err.detail?.rejected?.forEach((r) => toast.error(`${r.filename}: ${r.error}`))
      toast.error(err.message)
      setProgress(null)
    }
  }

  return (
    <AudioPlayerProvider>
      <div className="bg-surface overflow-hidden rounded-2xl">
        <div
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            add(e.dataTransfer.files)
          }}
          className={cn("relative rounded-2xl transition-colors", dragging && "bg-gray-alpha-100")}
        >
          {recording ? (
            <div className="flex min-h-45 flex-col items-center justify-center gap-4 p-5">
              <LiveWaveform active stream={recordingStream ?? undefined} height={56} barWidth={3} barGap={2} mode="static" className="w-full max-w-md" />
              <div className="flex items-center gap-3">
                <span className="text-negative flex items-center gap-1.5 text-sm font-medium tabular-nums">
                  <span className="bg-negative size-2 animate-pulse rounded-full" />
                  {clock(recSeconds)}
                </span>
                <button onClick={stopRecording} className={btn}>
                  <Square className="size-3.5 fill-current" />
                  {t("upload.stopRecording")}
                </button>
              </div>
            </div>
          ) : files.length === 0 ? (
            <div className="flex min-h-45 w-full flex-col items-center justify-center gap-4 p-5 text-center">
              <div className="flex flex-col items-center gap-3">
                <p className="text-sm">{t("upload.addRecordings")}</p>
                <p className="text-muted-foreground text-sm">{t("upload.dropHint")}</p>
              </div>
              <Actions
                onUpload={() => inputRef.current?.click()}
                onFolder={() => folderRef.current?.click()}
                onRecord={startRecording}
              />
            </div>
          ) : (
            <div className="p-2">
              <ul className="max-h-[320px] overflow-y-auto">
                {files.map((f) => (
                  <li
                    key={f.id}
                    className="hover:bg-gray-alpha-50 group flex h-12 items-center gap-3 rounded-xl px-2"
                  >
                    {f.error ? (
                      <span className="bg-negative-soft text-negative grid size-8 place-items-center rounded-full">
                        <FileAudio className="size-4" />
                      </span>
                    ) : (
                      <AudioPlayerButton
                        item={{ id: f.id, src: f.url }}
                        variant="outline"
                        size="icon"
                        className="size-8 rounded-full"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm">{f.file.name}</p>
                      <p className={cn("text-xs", f.error ? "text-negative" : "text-muted-foreground")}>
                        {f.error ?? `${bytes(f.file.size)} · ${f.duration != null ? fmtDuration(f.duration) : t("upload.reading")}`}
                      </p>
                    </div>
                    <button
                      onClick={() => remove(f.id)}
                      aria-label={t("upload.remove", { name: f.file.name })}
                      disabled={busy}
                      className="text-subtle hover:text-foreground hover:bg-gray-alpha-100 focus-ring grid size-7 place-items-center rounded-md opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                    >
                      <X className="size-4" />
                    </button>
                  </li>
                ))}
              </ul>
              <div className="flex items-center justify-center gap-2 py-2">
                <Actions
                  compact
                  onUpload={() => inputRef.current?.click()}
                  onFolder={() => folderRef.current?.click()}
                  onRecord={startRecording}
                />
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-3 pb-3">
          <Tooltip>
            <TooltipTrigger asChild>
              <span className={cn(btn, "cursor-default border-transparent bg-transparent")}>
                <Languages className="size-4" />
                {t("upload.autoDetect")}
              </span>
            </TooltipTrigger>
            <TooltipContent>{t("upload.autoDetectTip")}</TooltipContent>
          </Tooltip>
          <div className="ms-auto flex items-center gap-3">
            {busy ? (
              <ShimmeringText
                text={progress! < 100 ? t("upload.uploading", { p: progress! }) : t("upload.queuing")}
                className="text-sm"
              />
            ) : (
              <span className="text-muted-foreground text-sm tabular-nums">
                {valid.length
                  ? `${t("upload.files", { n: valid.length })} · ${bytes(totalSize)}${totalDur ? ` · ${fmtDuration(totalDur)}` : ""}`
                  : t("upload.noFiles")}
              </span>
            )}
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={submit}
                  disabled={!valid.length || busy || recording}
                  aria-label={t("upload.transcribe")}
                  className="bg-foreground text-background focus-ring disabled:bg-gray-alpha-200 disabled:text-background grid size-8 place-items-center rounded-full transition-colors"
                >
                  <ArrowUp className="size-4" strokeWidth={2.25} />
                </button>
              </TooltipTrigger>
              <TooltipContent>{t("upload.transcribe")}</TooltipContent>
            </Tooltip>
          </div>
        </div>
      </div>

      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPT.join(",") + ",audio/*"}
        hidden
        onChange={(e) => {
          if (e.target.files) add(e.target.files)
          e.target.value = ""
        }}
      />
      <input
        ref={folderRef}
        type="file"
        multiple
        hidden
        webkitdirectory=""
        onChange={(e) => {
          if (e.target.files) add(Array.from(e.target.files).filter((f) => !validate(f, t)))
          e.target.value = ""
        }}
      />
    </AudioPlayerProvider>
  )
}

const btn =
  "focus-ring inline-flex h-8 items-center gap-1.5 rounded-[10px] border border-gray-alpha-200 bg-background px-2.5 text-[13px] font-medium text-muted-foreground transition-colors duration-75 hover:bg-gray-alpha-50 hover:text-foreground"

function Actions({
  onUpload,
  onFolder,
  onRecord,
  compact,
}: {
  onUpload: () => void
  onFolder: () => void
  onRecord: () => void
  compact?: boolean
}) {
  const { t } = useI18n()
  return (
    <div className="flex items-center gap-2">
      <button onClick={onUpload} className={btn}>
        <Upload className="size-4" />
        {compact ? t("upload.addFiles") : t("upload.upload")}
      </button>
      <Tooltip>
        <TooltipTrigger asChild>
          <button onClick={onFolder} className={cn(btn, "w-8 justify-center px-0")} aria-label={t("upload.uploadFolder")}>
            <FolderOpen className="size-4" />
          </button>
        </TooltipTrigger>
        <TooltipContent>{t("upload.uploadFolder")}</TooltipContent>
      </Tooltip>
      <Tooltip>
        <TooltipTrigger asChild>
          <button onClick={onRecord} className={cn(btn, "w-8 justify-center px-0")} aria-label={t("upload.record")}>
            <Mic className="size-4" />
          </button>
        </TooltipTrigger>
        <TooltipContent>{t("upload.record")}</TooltipContent>
      </Tooltip>
    </div>
  )
}
