"use client"

import { Download, Plus, Search } from "lucide-react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { Suspense, useEffect, useState } from "react"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader } from "@/components/spectral/bits"
import { CallsTable } from "@/components/spectral/calls-table"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useI18n, type EnumGroup } from "@/i18n/provider"
import { useCompany, usePurposeLabel } from "@/lib/company"

const ALL = "all"

export default function CallsPage() {
  return (
    <Suspense>
      <KeyedCalls />
    </Suspense>
  )
}

/** Remount when the header search pushes a new ?q= so the input picks it up. */
function KeyedCalls() {
  const initial = useSearchParams().get("q") ?? ""
  return <Calls key={initial} initialQuery={initial} />
}

function Calls({ initialQuery }: { initialQuery: string }) {
  const { t } = useI18n()
  const company = useCompany()
  const purposeLabel = usePurposeLabel()
  useBreadcrumbs([{ label: t("nav.calls") }])
  const [q, setQ] = useState(initialQuery)
  const [debounced, setDebounced] = useState(q)
  const [sentiment, setSentiment] = useState(ALL)
  const [purpose, setPurpose] = useState(ALL)
  const [intent, setIntent] = useState(ALL)

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(q), 250)
    return () => clearTimeout(timer)
  }, [q])

  const filters = new URLSearchParams()
  if (debounced.trim()) filters.set("q", debounced.trim())
  if (sentiment !== ALL) filters.set("sentiment", sentiment)
  if (purpose !== ALL) filters.set("purpose", purpose)
  if (intent !== ALL) filters.set("intent", intent)
  const filtered = filters.toString() !== ""

  return (
    <div className="mx-auto w-full max-w-[1130px]">
      <PageHeader
        title={t("callsPage.title")}
        description={t("callsPage.description")}
        actions={
          <>
            <a href={`/api/calls/export?${filters}`} className={outlineBtn}>
              <Download className="size-4" />
              {t("callsPage.exportCsv")}
            </a>
            <Link
              href="/"
              className="bg-foreground text-background focus-ring hover:bg-foreground/85 inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[13px] font-medium"
            >
              <Plus className="size-4" />
              {t("upload.upload")}
            </Link>
          </>
        }
      />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] flex-1">
          <Search className="text-subtle pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("callsPage.search")}
            className="placeholder:text-subtle focus-visible:border-foreground h-10 w-full rounded-[10px] border border-gray-alpha-200 bg-transparent ps-8 pe-3 text-sm outline-none"
          />
        </div>
        <Filter value={sentiment} onChange={setSentiment} placeholder={t("callsPage.sentiment")} options={["positive", "neutral", "negative"]} />
        <Filter value={purpose} onChange={setPurpose} placeholder={t("callsPage.purpose")} options={(company?.categories ?? []).map((c) => c.key)} label={purposeLabel} />
        <Filter value={intent} onChange={setIntent} placeholder={t("callsPage.intent")} options={["complaint", "information_request", "service_request", "incident_report", "emergency", "follow_up", "other"]} group="intent" />
      </div>

      <CallsTable query={`${filters}&limit=200`} empty={filtered ? t("callsPage.tryFilters") : t("callsPage.uploadToStart")} />
    </div>
  )
}

const outlineBtn =
  "focus-ring hover:bg-gray-alpha-50 inline-flex h-8 items-center gap-1.5 rounded-[10px] border border-gray-alpha-200 px-2.5 text-[13px] font-medium"

function Filter({
  value,
  onChange,
  placeholder,
  options,
  group = "enum",
  label,
}: {
  value: string
  onChange: (v: string) => void
  placeholder: string
  options: string[]
  group?: EnumGroup
  label?: (key: string) => string
}) {
  const { t, tl } = useI18n()
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="h-10! min-w-[140px] rounded-[10px] border-gray-alpha-200 text-sm shadow-none">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>
          {t("callsPage.all")} · {placeholder}
        </SelectItem>
        {options.map((o) => (
          <SelectItem key={o} value={o}>
            {label ? label(o) : tl(group, o)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
