"use client"

import { useState } from "react"
import useSWR from "swr"
import { toast } from "sonner"
import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader } from "@/components/spectral/bits"
import { useI18n } from "@/i18n/provider"
import { fetcher, postJson, type CallRow } from "@/lib/api"

const analysisModels = [
  { id: "google/gemma-4-31b-it", label: "Gemma 4 31B", endpoint: "openrouter", service: "OpenRouter" },
  { id: "google/gemma-4-26b-a4b-it", label: "Gemma 4 26B A4B", endpoint: "openrouter", service: "OpenRouter" },
] as const

const tasks = ["analysis", "cleanup", "translation", "assistant"] as const
type TaskName = typeof tasks[number]
type Task = {
  provider?: "inherit" | "local" | "hosted"
  endpoint?: string
  model?: string
  instructions?: string
  temperature?: number | null
  timeout?: number | null
  output_limit?: number | null
  enabled?: boolean | null
  tools?: boolean | null
}
type Preset = {
  name: string
  default: Task
  tasks: Partial<Record<TaskName, Task>>
  asr_engine: string
  checkpoint: string
  language: string
  punctuation: boolean
  asr_translate?: boolean
  channel_roles?: string
  chunk_seconds: number
  lead_in: number
  priority_instructions: string
  category_instructions: string
  require_evidence: boolean
}
type State = {
  active: Preset
  previous: Preset | null
  saved: Record<string, Preset>
  effective: Record<TaskName, Task>
  local_configured: boolean
  asr: { ready?: boolean; device?: string; translation?: { enabled: boolean; ready: boolean; device?: string | null } } | null
  checkpoints: string[]
  hosted_profiles: string[]
}
type Result = { model: string; provider: string; seconds: number; output: unknown; error: string | null }
const field = "w-full rounded-lg border border-gray-alpha-200 bg-background px-3 py-2 text-sm"
const button = "rounded-lg border border-gray-alpha-200 px-3 py-2 text-sm font-medium hover:bg-gray-alpha-50 disabled:opacity-40"
const card = "space-y-4 rounded-2xl border border-gray-alpha-200 p-5"

function Choice({ label, value, options, change }: { label: string; value: string; options: (string | [string, string])[]; change: (value: string) => void }) {
  return <label className="block space-y-1 text-sm"><span>{label}</span>
    <select className={field} value={value} onChange={(event) => change(event.target.value)}>
      {options.map((option) => {
        const [key, name] = typeof option === "string" ? [option, option] : option
        return <option key={key} value={key}>{name}</option>
      })}
    </select>
  </label>
}

function TaskFields({ task, update, assistant, profiles, analysis }: { profiles: string[]; task: Task; update: (task: Task) => void; assistant: boolean; analysis: boolean }) {
  const { t } = useI18n()
  const availableModels = analysisModels.filter((entry) => profiles.includes(entry.endpoint))
  return <div className="grid gap-3 sm:grid-cols-2">
    {analysis && availableModels.length > 0 && (
      <fieldset className="space-y-2 sm:col-span-2">
        <legend className="text-sm font-medium">{t("presentation.analysisChoices")}</legend>
        <div className="flex flex-wrap gap-2">
          {availableModels.map(({ id, label, endpoint, service }) => {
            const selected = task.endpoint === endpoint && task.model === id
            return (
              <button key={id} type="button" aria-pressed={selected} className={button + (selected ? " bg-foreground text-background hover:bg-foreground/85" : "")}
                onClick={() => update({ ...task, provider: "hosted", endpoint, model: id })}>
                {label} · {service}
              </button>
            )
          })}
        </div>
      </fieldset>
    )}
    <Choice label={t("presentation.provider")} value={task.provider ?? "inherit"} options={[["inherit", t("presentation.inherit")], ["hosted", t("presentation.hosted")], ["local", t("presentation.local")]]}
      change={(provider) => update({ ...task, provider: provider as Task["provider"] })} />
    {task.provider !== "local" && <Choice label={t("presentation.profile")} value={task.endpoint ?? ""}
      options={[["", t("presentation.profileDefault")], ...profiles]} change={(endpoint) => update({ ...task, endpoint })} />}
    <label className="space-y-1 text-sm">{t("presentation.model")}<input className={field} value={task.model ?? ""} placeholder={t("presentation.endpointDefault")}
      onChange={(event) => update({ ...task, model: event.target.value })} /></label>
    {([["temperature", t("presentation.temperature"), 0, 2, 0.05], ["timeout", t("presentation.timeout"), 5, 600, 1], ["output_limit", t("presentation.limit"), 128, 32768, 1]] as const).map(([key, label, min, max, step]) =>
      <label className="space-y-1 text-sm" key={key}>{label}<input className={field} type="number" min={min} max={max} step={step} value={task[key] ?? ""} placeholder={t("presentation.inherit")}
        onChange={(event) => update({ ...task, [key]: event.target.value === "" ? null : Number(event.target.value) })} /></label>)}
    <Choice label={t("presentation.taskState")} value={String(task.enabled ?? "inherit")} options={[["inherit", t("presentation.inherit")], ["true", t("presentation.enabled")], ["false", t("presentation.disabled")]]}
      change={(value) => update({ ...task, enabled: value === "inherit" ? null : value === "true" })} />
    {assistant && <Choice label={t("presentation.tools")} value={String(task.tools ?? "inherit")} options={[["inherit", t("presentation.inherit")], ["true", t("presentation.enabled")], ["false", t("presentation.contextOnly")]]}
      change={(value) => update({ ...task, tools: value === "inherit" ? null : value === "true" })} />}
    <label className="space-y-1 text-sm sm:col-span-2">{t("presentation.instructions")}<textarea className={field} rows={4} value={task.instructions ?? ""}
      onChange={(event) => update({ ...task, instructions: event.target.value })} /></label>
  </div>
}

export default function DevPage() {
  const { t } = useI18n()
  const { data, error, mutate } = useSWR<State>("/api/dev", fetcher, { revalidateOnFocus: false })
  useBreadcrumbs([{ label: t("presentation.title") }])
  if (error) return <p role="alert" className="p-4 text-sm">{error.message}</p>
  if (!data) return <p className="p-4 text-sm">{t("presentation.loading")}</p>
  return <Controls state={data} refresh={mutate} />
}

function Controls({ state, refresh }: { state: State; refresh: () => Promise<unknown> }) {
  const { t } = useI18n()
  const taskOptions = tasks.map((task): [TaskName, string] => [task, t(`presentation.${task}`)])
  const [draft, setDraft] = useState(state.active)
  const [section, setSection] = useState<TaskName | "default">("analysis")
  const [trial, setTrial] = useState<TaskName>("analysis")
  const [call, setCall] = useState("")
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ current: Result; candidate: Result }>()
  const { data: recordings } = useSWR<CallRow[]>("/api/calls?limit=100", fetcher)
  const edit = (change: Partial<Preset>) => setDraft((old) => ({ ...old, ...change }))

  async function act(action: "save" | "activate" | "rollback") {
    setBusy(true)
    try {
      const response = await postJson<State>("/api/dev", { action, preset: draft })
      if (action === "rollback") setDraft(response.active)
      await refresh()
      toast.success(action === "activate" ? t("presentation.activated") : action === "rollback" ? t("presentation.restored") : t("presentation.saved"))
    } catch (error) {
      toast.error((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function compare() {
    setBusy(true)
    setResult(undefined)
    try {
      setResult(await postJson("/api/dev/compare", { call_id: call, task: trial, preset: draft }))
    } catch (error) {
      toast.error((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-5">
      <PageHeader title={t("presentation.title")} description={t("presentation.active", { name: state.active.name })} />
      <section className={card}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-sm">{t("presentation.presetName")}<input className={field} value={draft.name} onChange={(event) => edit({ name: event.target.value })} /></label>
          <Choice label={t("presentation.loadPreset")} value="" options={[["", t("presentation.choosePreset")], ...Object.keys(state.saved)]}
            change={(name) => { if (state.saved[name]) setDraft(state.saved[name]) }} />
        </div>
        <div className="flex flex-wrap gap-2">
          <button className={button} disabled={busy} onClick={() => act("save")}>{t("presentation.savePreset")}</button>
          <button className={button + " bg-foreground text-background hover:bg-foreground/85"} disabled={busy} onClick={() => act("activate")}>{t("presentation.activate")}</button>
          <button className={button} disabled={busy || !state.previous} onClick={() => act("rollback")}>{t("presentation.rollback")}</button>
          <button className={button} disabled={busy} onClick={() => setDraft(state.active)}>{t("presentation.reset")}</button>
        </div>
      </section>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <section className={card}>
          <h2 className="font-medium">{t("presentation.tasks")}</h2>
          <Choice label={t("presentation.configure")} value={section} options={[["default", t("presentation.default")], ...taskOptions]} change={(value) => setSection(value as typeof section)} />
          <TaskFields analysis={section === "analysis"} profiles={state.hosted_profiles} task={section === "default" ? draft.default : draft.tasks[section] ?? {}} assistant={section === "assistant" || section === "default"}
            update={(task) => section === "default" ? edit({ default: task }) : edit({ tasks: { ...draft.tasks, [section]: task } })} />
          <p className="text-muted-foreground text-xs">{t(state.local_configured ? "presentation.localConfigured" : "presentation.localMissing")}</p>
          <details className="text-sm">
            <summary className="cursor-pointer">{t("presentation.effective")}</summary>
            {tasks.map((name) => <p className="mt-1 break-words" key={name}>{t(`presentation.${name}`)} · {t(state.effective[name].provider === "local" ? "presentation.local" : "presentation.hosted")} · {state.effective[name].model || t("presentation.modelRequired")}{state.effective[name].instructions && <span className="text-muted-foreground block whitespace-pre-wrap">{state.effective[name].instructions}</span>}</p>)}
          </details>
        </section>
        <section className={card}>
          <h2 className="font-medium">{t("presentation.asrReview")}</h2>
          <p className="text-muted-foreground text-xs">{state.asr?.ready ? t("presentation.asrReady", { device: state.asr.device ?? "—" }) : t("presentation.asrNotReady")}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <Choice label={t("presentation.asrEngine")} value={draft.asr_engine} options={[["configured", t("presentation.serverDefault")], ["http", t("presentation.localHttp")], ["mock", t("presentation.mock")]]} change={(asr_engine) => edit({ asr_engine })} />
            <Choice label={t("presentation.checkpoint")} value={draft.checkpoint} options={[["", t("presentation.serverDefault")], ...(state.checkpoints ?? [])]} change={(checkpoint) => edit({ checkpoint })} />
            <Choice label={t("presentation.hint")} value={draft.language} options={["ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"]} change={(language) => edit({ language })} />
            <Choice label={t("presentation.stereo")} value={draft.channel_roles ?? "none"} options={[["none", t("presentation.unassigned")], ["agent_left", t("presentation.agentLeft")], ["caller_left", t("presentation.callerLeft")]]} change={(channel_roles) => edit({ channel_roles })} />
            <Choice label={t("presentation.timing")} value={String(draft.chunk_seconds)} options={[["0", t("presentation.whole")], ...[4, 6, 8, 12, 16, 20, 25, 30].map((value): [string, string] => [String(value), t("presentation.chunks", { n: value })])]} change={(value) => edit({ chunk_seconds: Number(value) })} />
            <label className="space-y-1 text-sm">{t("presentation.leadIn")}<input type="number" min="0" max="5" step="0.1" className={field} value={draft.lead_in} onChange={(event) => edit({ lead_in: Number(event.target.value) })} /></label>
            <div className="space-y-2">
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.asr_translate ?? true}
                onChange={(event) => edit({ asr_translate: event.target.checked })} /> {t("presentation.asrTranslate")}</label>
              <p className="text-muted-foreground text-xs">{t("presentation.asrTranslateHint")}</p>
              {(draft.asr_translate ?? true) && state.asr?.translation && <p className="text-muted-foreground text-xs">
                {state.asr.translation.ready ? t("presentation.translatorReady", { device: state.asr.translation.device ?? "—" }) : t("presentation.translatorUnavailable")}
              </p>}
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.punctuation} onChange={(event) => edit({ punctuation: event.target.checked })} /> {t("presentation.punctuation")}</label>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.require_evidence} onChange={(event) => edit({ require_evidence: event.target.checked })} /> {t("presentation.evidence")}</label>
            </div>
          </div>
          <label className="space-y-1 text-sm">{t("presentation.priority")}<textarea rows={3} className={field} value={draft.priority_instructions} onChange={(event) => edit({ priority_instructions: event.target.value })} /></label>
          <label className="space-y-1 text-sm">{t("presentation.category")}<textarea rows={3} className={field} value={draft.category_instructions} onChange={(event) => edit({ category_instructions: event.target.value })} /></label>
        </section>
      </div>
      <section className={card}>
        <h2 className="font-medium">{t("presentation.rehearse")}</h2>
        <div className="grid items-end gap-3 sm:grid-cols-[1fr_12rem_auto]">
          <Choice label={t("presentation.recording")} value={call} options={[["", t("presentation.chooseRecording")], ...(recordings ?? []).filter((row) => row.status === "done" || row.status === "failed").map((row): [string, string] => [row.id, row.filename])]} change={setCall} />
          <Choice label={t("presentation.task")} value={trial} options={taskOptions} change={(value) => setTrial(value as TaskName)} />
          <button className={button} disabled={!call || busy} onClick={compare}>{busy ? t("presentation.working") : t("presentation.compare")}</button>
        </div>
        {result && <div className="grid gap-4 sm:grid-cols-2">
          {(["current", "candidate"] as const).map((key) => {
            const run = result[key]
            return <article className="min-w-0 rounded-xl border border-gray-alpha-200 p-3" key={key}>
              <h3 className="text-sm font-medium capitalize">{t(`presentation.${key}`)}</h3>
              <p className="text-muted-foreground mb-2 text-xs">{run.provider} · {run.model} · {run.seconds}s</p>
              <pre dir="auto" className="max-h-96 overflow-auto whitespace-pre-wrap break-words text-xs">{run.error ?? (typeof run.output === "string" ? run.output : JSON.stringify(run.output, null, 2))}</pre>
            </article>
          })}
        </div>}
      </section>
    </main>
  )
}
