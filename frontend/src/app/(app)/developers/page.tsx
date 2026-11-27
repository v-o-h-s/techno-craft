"use client"

import { formatDistanceToNow } from "date-fns"
import { arDZ, enUS, fr as frDate } from "date-fns/locale"
import { Check, Copy, Eye, EyeOff, KeyRound, Loader2, RotateCcw, Send, Trash2 } from "lucide-react"
import Link from "next/link"
import { useState, useSyncExternalStore } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader, Pill, Section } from "@/components/spectral/bits"
import { errorMessage, inputCls, outlineBtn } from "@/components/spectral/company-form"
import { useI18n } from "@/i18n/provider"
import { api, fetcher, postJson, type ApiKey, type WebhookConfig, type WebhookDelivery } from "@/lib/api"
import { useMe } from "@/lib/company"
import { cn } from "@/lib/utils"

const DATE_LOCALES = { en: enUS, fr: frDate, ar: arDZ }

const noop = () => () => {}

const primaryBtn =
  "bg-foreground text-background focus-ring hover:bg-foreground/85 disabled:bg-gray-alpha-200 disabled:text-muted-foreground inline-flex h-10 items-center gap-1.5 rounded-[10px] px-3 text-[13px] font-medium"

export default function DevelopersPage() {
  const { t } = useI18n()
  useBreadcrumbs([{ label: t("nav.developers") }])
  const { data: me } = useMe()
  const owner = me?.company_role === "owner"
  // Same origin as the dashboard: Next rewrites /v1 to the API.
  const base = useSyncExternalStore(noop, () => window.location.origin, () => "")

  return (
    <div className="mx-auto w-full max-w-[860px]">
      <PageHeader title={t("developer.title")} description={t("developer.description")} />
      <div className="flex flex-col gap-4">
        {me && !owner && <p className="bg-gray-alpha-100 text-muted-foreground rounded-[10px] px-3 py-2 text-[13px]">{t("developer.ownerOnly")}</p>}
        {owner && <KeysSection />}
        {owner && <WebhookSection />}
        <Quickstart base={base} />
      </div>
    </div>
  )
}

function useAgo() {
  const { locale } = useI18n()
  return (iso: string) => formatDistanceToNow(new Date(iso), { addSuffix: true, locale: DATE_LOCALES[locale] })
}

function KeysSection() {
  const { t } = useI18n()
  const ago = useAgo()
  const { data: keys, mutate } = useSWR<ApiKey[]>("/api/developer/keys", fetcher)
  const [name, setName] = useState("")
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<ApiKey | null>(null)

  async function create(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim() || busy) return
    setBusy(true)
    try {
      const key = await postJson<ApiKey>("/api/developer/keys", { name: name.trim() })
      setCreated(key)
      setName("")
      await mutate()
    } catch (err) {
      toast.error(errorMessage(err, t("auth.error")))
    } finally {
      setBusy(false)
    }
  }

  async function revoke(k: ApiKey) {
    if (!confirm(t("developer.confirmRevoke", { name: k.name }))) return
    try {
      await api(`/api/developer/keys/${k.id}`, { method: "DELETE" })
      if (created?.id === k.id) setCreated(null)
      await mutate()
      toast.success(t("developer.revoked"))
    } catch (err) {
      toast.error(errorMessage(err, t("auth.error")))
    }
  }

  return (
    <Section title={t("developer.keys")} description={t("developer.keysDesc")}>
      {created?.key && (
        <div className="bg-warning-soft mb-4 rounded-xl p-3">
          <p className="mb-2 text-[13px] font-medium">{t("developer.copyNow")}</p>
          <div className="flex gap-2">
            <code dir="ltr" className="bg-background min-w-0 flex-1 truncate rounded-lg border border-gray-alpha-200 px-3 py-2 font-mono text-xs">
              {created.key}
            </code>
            <CopyButton value={created.key} />
          </div>
        </div>
      )}
      {keys === undefined ? (
        <Loader2 className="text-subtle size-4 animate-spin" />
      ) : keys.length ? (
        <ul className="mb-4 divide-y divide-gray-alpha-100 rounded-xl border border-gray-alpha-200">
          {keys.map((k) => (
            <li key={k.id} className="flex items-center gap-3 px-3 py-2.5">
              <KeyRound className="text-subtle size-4 shrink-0" />
              <div className="min-w-0 flex-1">
                <p dir="auto" className="truncate text-sm font-medium">{k.name}</p>
                <p className="text-subtle text-xs">
                  <span dir="ltr" className="font-mono">{k.prefix}…</span>
                  {" · "}
                  {t("developer.created", { t: ago(k.created_at) })}
                  {" · "}
                  {k.last_used_at ? t("developer.lastUsed", { t: ago(k.last_used_at) }) : t("developer.neverUsed")}
                </p>
              </div>
              <button type="button" onClick={() => revoke(k)} className={cn(outlineBtn, "text-negative")}>
                {t("developer.revoke")}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground mb-4 text-sm">{t("developer.noKeys")}</p>
      )}
      <form onSubmit={create} className="flex gap-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t("developer.keyNamePlaceholder")}
          aria-label={t("developer.keyName")}
          maxLength={60}
          dir="auto"
          className={cn(inputCls, "flex-1")}
        />
        <button type="submit" disabled={!name.trim() || busy} className={primaryBtn}>
          {busy && <Loader2 className="size-3.5 animate-spin" />}
          {t("developer.createKey")}
        </button>
      </form>
    </Section>
  )
}

function WebhookSection() {
  const { t } = useI18n()
  const { data, mutate } = useSWR<WebhookConfig>("/api/developer/webhook", fetcher, {
    // Deliveries land in the background as calls finish.
    refreshInterval: 10000,
  })
  const [url, setUrl] = useState<string | null>(null)
  const [reveal, setReveal] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const value = url ?? data?.url ?? ""

  async function run(name: string, fn: () => Promise<unknown>, success?: string) {
    setBusy(name)
    try {
      await fn()
      if (success) toast.success(success)
    } catch (err) {
      toast.error(errorMessage(err, t("auth.error")))
    } finally {
      setBusy(null)
    }
  }

  const save = (e: React.FormEvent) => {
    e.preventDefault()
    if (!value.trim()) return
    run("save", async () => {
      await mutate(await api<WebhookConfig>("/api/developer/webhook", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: value.trim() }),
      }))
      setUrl(null)
    }, t("developer.webhookSaved"))
  }

  const test = () =>
    run("test", async () => {
      const r = await postJson<WebhookDelivery>("/api/developer/webhook/test")
      await mutate()
      if (r.error) throw new Error(r.error)
      toast.success(t("developer.testOk", { code: r.status_code ?? "" }))
    })

  const rotate = () => {
    if (!confirm(t("developer.confirmRotate"))) return
    run("rotate", async () => mutate(await postJson<WebhookConfig>("/api/developer/webhook/rotate")), t("developer.rotated"))
  }

  const remove = () => {
    if (!confirm(t("developer.confirmRemoveWebhook"))) return
    run("remove", async () => {
      await api("/api/developer/webhook", { method: "DELETE" })
      setUrl(null)
      await mutate()
    })
  }

  return (
    <Section title={t("developer.webhook")} description={t("developer.webhookDesc")}>
      <form onSubmit={save} className="flex gap-2">
        <input
          value={value}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://crm.example.dz/spectral/webhook"
          aria-label={t("developer.webhookUrl")}
          type="url"
          dir="ltr"
          className={cn(inputCls, "flex-1 font-mono text-[13px]")}
        />
        <button type="submit" disabled={!value.trim() || value.trim() === data?.url || !!busy} className={primaryBtn}>
          {busy === "save" && <Loader2 className="size-3.5 animate-spin" />}
          {t("developer.save")}
        </button>
      </form>

      {data?.url && data.secret && (
        <>
          <p className="mt-5 mb-1.5 text-sm font-medium">{t("developer.secret")}</p>
          <p className="text-subtle mb-2 text-xs">{t("developer.secretHint")}</p>
          <div className="flex flex-wrap gap-2">
            <code dir="ltr" className="bg-gray-alpha-50 min-w-0 flex-1 truncate rounded-lg border border-gray-alpha-200 px-3 py-2 font-mono text-xs">
              {reveal ? data.secret : `whsec_${"•".repeat(24)}`}
            </code>
            <button type="button" onClick={() => setReveal((r) => !r)} className={cn(outlineBtn, "h-auto")} aria-label={t(reveal ? "developer.hide" : "developer.show")}>
              {reveal ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
            </button>
            <CopyButton value={data.secret} />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={test} disabled={!!busy} className={outlineBtn}>
              {busy === "test" ? <Loader2 className="size-3.5 animate-spin" /> : <Send className="size-3.5" />}
              {t("developer.sendTest")}
            </button>
            <button type="button" onClick={rotate} disabled={!!busy} className={outlineBtn}>
              <RotateCcw className="size-3.5" />
              {t("developer.rotate")}
            </button>
            <button type="button" onClick={remove} disabled={!!busy} className={cn(outlineBtn, "text-negative")}>
              <Trash2 className="size-3.5" />
              {t("developer.removeWebhook")}
            </button>
          </div>
          <Deliveries rows={data.deliveries} />
        </>
      )}
    </Section>
  )
}

function Deliveries({ rows }: { rows: WebhookDelivery[] }) {
  const { t } = useI18n()
  const ago = useAgo()
  return (
    <>
      <p className="mt-6 mb-2 text-sm font-medium">{t("developer.deliveries")}</p>
      {rows.length ? (
        <ul className="divide-y divide-gray-alpha-100 rounded-xl border border-gray-alpha-200 text-[13px]">
          {rows.map((d) => {
            const ok = d.status_code != null && d.status_code >= 200 && d.status_code < 300
            return (
              <li key={d.id} className="flex items-center gap-3 px-3 py-2">
                <Pill tone={ok ? "positive" : "negative"} className="tabular">{d.status_code ?? t("developer.noResponse")}</Pill>
                <span dir="ltr" className="font-mono text-xs">{d.event}</span>
                {d.call_id && (
                  <Link href={`/calls/${d.call_id}`} className="text-muted-foreground hover:text-foreground text-xs underline-offset-2 hover:underline">
                    {t("developer.viewCall")}
                  </Link>
                )}
                {d.error && !ok && <span dir="auto" className="text-negative min-w-0 truncate text-xs">{d.error}</span>}
                <span className="text-subtle ms-auto shrink-0 text-xs">
                  {d.attempts > 1 && `${t("developer.attempts", { n: d.attempts })} · `}
                  {ago(d.created_at)}
                </span>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="text-muted-foreground text-sm">{t("developer.noDeliveries")}</p>
      )}
    </>
  )
}

function Quickstart({ base }: { base: string }) {
  const { t } = useI18n()
  const steps = [
    {
      title: t("developer.qsSend"),
      body: t("developer.qsSendDesc"),
      code: `curl ${base}/v1/calls \\
  -H "Authorization: Bearer $SPECTRAL_API_KEY" \\
  -F file=@recording.mp3 \\
  -F external_id=PBX-2026-0001`,
    },
    {
      title: t("developer.qsWebhook"),
      body: t("developer.qsWebhookDesc"),
      code: `POST https://your-system/webhook
Spectral-Event: call.completed
Spectral-Signature: t=1795743340,v1=5f2c…

{
  "id": "evt_…",
  "type": "call.completed",
  "data": {
    "id": "16d1291f-…", "external_id": "PBX-2026-0001", "status": "done",
    "analysis": {
      "summary": "…", "sentiment": { "label": "negative", "score": -0.6, "trajectory": "improved" },
      "purpose": { "key": "power_outage", "label": "power outage", "detail": "…" },
      "intent": "incident_report", "risk_flags": ["safety_hazard"],
      "action_items": ["…"], "entities": { "location": "Bab Ezzouar", "reference_number": null },
      "agent": { "score": 82, "feedback": "…" }
    },
    "transcript": { "segments": [{ "speaker": "customer", "start_sec": 0, "end_sec": 2.5,
      "text": "ألو، الضو مقطوع عندنا", "translation_en": "Hello, our power is out" }] }
  }
}`,
    },
    {
      title: t("developer.qsVerify"),
      body: t("developer.qsVerifyDesc"),
      code: `import hmac, hashlib

def is_from_spectral(raw_body: bytes, header: str, secret: str) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])`,
    },
    {
      title: t("developer.qsPull"),
      body: t("developer.qsPullDesc"),
      code: `# One call, with its analysis
curl ${base}/v1/calls/{id} -H "Authorization: Bearer $SPECTRAL_API_KEY"

# Transcript as json, txt or srt
curl "${base}/v1/calls/{id}/transcript?format=srt" -H "Authorization: Bearer $SPECTRAL_API_KEY"

# Everything finished since your last sync (pass next_since back next time)
curl "${base}/v1/calls?since=2026-11-27T00:00:00Z" -H "Authorization: Bearer $SPECTRAL_API_KEY"

# Look a call up by your own ID
curl "${base}/v1/calls?external_id=PBX-2026-0001" -H "Authorization: Bearer $SPECTRAL_API_KEY"`,
    },
  ]
  return (
    <Section
      title={t("developer.quickstart")}
      description={t("developer.quickstartDesc")}
      actions={
        <a href="http://localhost:8000/docs#/Public%20API" target="_blank" rel="noreferrer" className={outlineBtn}>
          {t("developer.reference")}
        </a>
      }
    >
      <ol className="flex flex-col gap-6">
        {steps.map((s, i) => (
          <li key={i} className="flex gap-3">
            <span className="bg-gray-alpha-100 grid size-6 shrink-0 place-items-center rounded-full text-xs font-semibold">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium">{s.title}</p>
              <p className="text-muted-foreground mt-0.5 mb-2 text-[13px]">{s.body}</p>
              <CodeBlock code={s.code} />
            </div>
          </li>
        ))}
      </ol>
    </Section>
  )
}

function CodeBlock({ code }: { code: string }) {
  return (
    <div className="group relative">
      <pre dir="ltr" className="bg-gray-alpha-50 overflow-x-auto rounded-xl border border-gray-alpha-200 p-3 pe-12 text-start font-mono text-xs leading-relaxed">
        {code}
      </pre>
      <div className="absolute end-2 top-2">
        <CopyButton value={code} small />
      </div>
    </div>
  )
}

function CopyButton({ value, small }: { value: string; small?: boolean }) {
  const { t } = useI18n()
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      aria-label={t("developer.copy")}
      onClick={async () => {
        await navigator.clipboard.writeText(value)
        setDone(true)
        setTimeout(() => setDone(false), 1500)
      }}
      className={cn(outlineBtn, small ? "bg-background h-7 px-2" : "h-auto")}
    >
      {done ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
    </button>
  )
}
